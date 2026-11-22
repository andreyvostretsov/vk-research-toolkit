from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .group_ranking import GroupMetrics, evaluate_group
from .group_relevance import RelevanceResult, score_relevance
from .profiles import ProfileError, RelevanceProfile
from .project import ProjectProfile
from .vk_collector import VKClient
from .vk_search import GroupCandidate, VKCatalogSearcher


@dataclass
class SearchRow:
    candidate: GroupCandidate
    relevance: RelevanceResult
    activity: GroupMetrics | None
    final: float
    verdict: str
    description: str
    error: str = ""


def resolve_city(client: VKClient, city: str) -> int | None:
    if not city.strip():
        return None
    response = client.call("database.getCities", q=city, count=1)
    items = response.get("items", []) if isinstance(response, dict) else []
    if not items:
        raise RuntimeError(f"VK city not found: {city}")
    return int(items[0]["id"])


def prefilter(
    candidates: list[GroupCandidate],
    min_members: int,
    min_relevance: int,
    max_candidates: int,
    relevance_profile: RelevanceProfile,
) -> list[GroupCandidate]:
    ranked: list[tuple[int, GroupCandidate]] = []
    for candidate in candidates:
        if candidate.is_closed or candidate.members_count < min_members:
            continue
        queries = candidate.query.split(" | ") if candidate.query else [""]
        relevance = max(
            score_relevance(
                candidate.name, candidate.category, "", query, relevance_profile
            ).score
            for query in queries
        )
        if relevance < min_relevance - 15:
            continue
        ranked.append((relevance, candidate))
    ranked.sort(key=lambda item: (-item[0], -item[1].members_count, item[1].name))
    selected = [candidate for _, candidate in ranked]
    if max_candidates > 0:
        selected = selected[:max_candidates]
    return selected


def inspect_candidate(
    client: VKClient,
    candidate: GroupCandidate,
    count: int,
    relevance_profile: RelevanceProfile,
) -> tuple[GroupMetrics, RelevanceResult, str]:
    payload = client.call(
        "groups.getById",
        group_id=str(candidate.group_id),
        fields="description,members_count,is_closed,type,screen_name,status",
    )
    groups = payload.get("groups", []) if isinstance(payload, dict) else payload
    if not groups:
        raise RuntimeError(f"group not found: {candidate.group_id}")
    info = groups[0]
    description = str(info.get("description", "") or "")
    wall = client.call(
        "wall.get",
        owner_id=-int(info["id"]),
        count=min(max(count, 1), 100),
        filter="all",
    )
    posts = wall.get("items", []) if isinstance(wall, dict) else []
    metrics = evaluate_group(str(candidate.group_id), info, posts)
    queries = candidate.query.split(" | ") if candidate.query else [""]
    relevance = max(
        (
            score_relevance(
                str(info.get("name", "")),
                candidate.category,
                description,
                query,
                relevance_profile,
            )
            for query in queries
        ),
        key=lambda result: result.score,
    )
    return metrics, relevance, description


def decide(activity: int, relevance: RelevanceResult, min_relevance: int) -> tuple[float, str]:
    final = round(0.6 * activity + 0.4 * relevance.score, 1)
    if relevance.excluded or relevance.score < min_relevance:
        return final, "reject"
    if relevance.score >= 55 and activity >= 45:
        return final, "recommended"
    if relevance.score >= 28 and activity >= 25:
        return final, "borderline"
    return final, "reject"


def write_csv(rows: list[SearchRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "query",
        "group_id",
        "screen_name",
        "name",
        "category",
        "members_count",
        "relevance",
        "activity",
        "final",
        "verdict",
        "last_post",
        "posts",
        "posts_with_comments",
        "total_comments",
        "avg_comments",
        "comment_share",
        "reasons",
        "url",
        "description",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            metrics = row.activity
            writer.writerow(
                {
                    "query": row.candidate.query,
                    "group_id": row.candidate.group_id,
                    "screen_name": row.candidate.screen_name,
                    "name": row.candidate.name,
                    "category": row.candidate.category,
                    "members_count": row.candidate.members_count,
                    "relevance": row.relevance.score,
                    "activity": metrics.score if metrics else "",
                    "final": row.final,
                    "verdict": row.verdict,
                    "last_post": metrics.latest_post if metrics else "",
                    "posts": metrics.posts if metrics else "",
                    "posts_with_comments": metrics.posts_with_comments if metrics else "",
                    "total_comments": metrics.total_comments if metrics else "",
                    "avg_comments": metrics.avg_comments if metrics else "",
                    "comment_share": metrics.comment_share if metrics else "",
                    "reasons": row.relevance.reasons,
                    "url": f"https://vk.com/{row.candidate.screen_name}",
                    "description": row.description[:1000],
                }
            )


def run_discovery(
    profile: ProjectProfile,
    queries: list[str] | None = None,
    count: int = 30,
    min_members: int = 0,
    min_relevance: int | None = None,
    max_candidates: int = 45,
    delay: float = 1.0,
    output: Path | None = None,
    no_api: bool = False,
    token: str | None = None,
) -> list[SearchRow]:
    if profile.relevance is None:
        raise ProfileError(f"{profile.root}: discover requires a relevance profile")

    selected_queries = [query for query in (queries or profile.queries) if query.strip()]
    if not selected_queries:
        raise ProfileError("No search queries: fill project.yaml or pass --query")

    active_min_relevance = min_relevance if min_relevance is not None else profile.relevance.min_score
    client = VKClient(token=token) if token else None

    city_id = profile.city_id
    if city_id is None and client is not None and profile.city:
        try:
            city_id = resolve_city(client, profile.city)
        except RuntimeError as exc:
            raise ProfileError(str(exc)) from exc

    searcher = VKCatalogSearcher(delay=delay)
    candidates = searcher.search_many(
        selected_queries,
        city_id=city_id,
        fallback_stems=profile.relevance.geo_stems,
    )
    selected = prefilter(
        candidates,
        min_members,
        active_min_relevance,
        max_candidates,
        profile.relevance,
    )

    rows: list[SearchRow] = []
    errors: list[str] = []
    for candidate in selected:
        if no_api:
            candidate_queries = candidate.query.split(" | ") if candidate.query else [""]
            relevance = max(
                (
                    score_relevance(
                        candidate.name,
                        candidate.category,
                        "",
                        query,
                        profile.relevance,
                    )
                    for query in candidate_queries
                ),
                key=lambda result: result.score,
            )
            rows.append(
                SearchRow(candidate, relevance, None, float(relevance.score), "candidate", "")
            )
            continue
        if client is None:
            raise ProfileError("VK_TOKEN is not set")
        try:
            metrics, relevance, description = inspect_candidate(
                client, candidate, count, profile.relevance
            )
        except RuntimeError as exc:
            errors.append(f"{candidate.screen_name}: {exc}")
            continue
        final, verdict = decide(metrics.score, relevance, active_min_relevance)
        rows.append(SearchRow(candidate, relevance, metrics, final, verdict, description))

    order = {"recommended": 0, "borderline": 1, "candidate": 2, "reject": 3}
    rows.sort(key=lambda row: (order.get(row.verdict, 3), -row.final, -row.relevance.score))

    if output is not None:
        write_csv(rows, Path(output))
    if errors:
        for message in errors:
            print(f"discover error: {message}")
    return rows
