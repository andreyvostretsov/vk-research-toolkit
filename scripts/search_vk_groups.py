from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import dataclass
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from src.group_ranking import GroupMetrics, evaluate_group
from src.group_relevance import RelevanceResult, score_relevance
from src.profiles import ProfileError, RelevanceProfile
from src.vk_collector import VKClient
from src.vk_search import GroupCandidate, VKCatalogSearcher


@dataclass
class SearchRow:
    candidate: GroupCandidate
    relevance: RelevanceResult
    activity: GroupMetrics | None
    final: float
    verdict: str
    description: str
    error: str = ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search public VK communities by keywords and rank them for research."
    )
    parser.add_argument("--query", action="append", default=[], help="Search query; repeatable.")
    parser.add_argument(
        "--queries-file",
        default="configs/search_queries.txt",
        help="Text file with one query per line.",
    )
    parser.add_argument(
        "--city",
        default="Тбилиси",
        help="VK city filter; empty string disables it.",
    )
    parser.add_argument("--city-id", type=int, default=None, help="Explicit VK city id.")
    parser.add_argument("--count", type=int, default=30, help="Recent posts per group.")
    parser.add_argument("--min-members", type=int, default=0, help="Skip smaller groups.")
    parser.add_argument(
        "--min-relevance",
        type=int,
        default=None,
        help="Drop candidates below this relevance score; defaults to the profile.",
    )
    parser.add_argument(
        "--relevance-profile",
        default="projects/migration_georgia/relevance.yaml",
        help="YAML file with the relevance terms and weights.",
    )
    parser.add_argument(
        "--max-candidates",
        type=int,
        default=45,
        help="How many candidates to check through the VK API; 0 means all.",
    )
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between catalog requests.")
    parser.add_argument(
        "--output",
        default="reports/group_search_results.csv",
        help="Where to write the ranked table.",
    )
    parser.add_argument("--no-api", action="store_true", help="Only harvest catalog candidates.")
    parser.add_argument("--token", default=None, help="VK token; defaults to VK_TOKEN.")
    return parser.parse_args()


def read_queries(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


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
            score_relevance(candidate.name, candidate.category, "", query, relevance_profile).score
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


def main() -> int:
    load_dotenv()
    args = parse_args()
    token = args.token or os.getenv("VK_TOKEN", "")
    if not token and not args.no_api:
        print("VK_TOKEN is not set. Put it into .env or pass --token.", file=sys.stderr)
        return 2

    queries = list(args.query)
    if not queries:
        queries = read_queries(Path(args.queries_file))
    if not queries:
        print(f"No queries. Fill {args.queries_file} or pass --query.", file=sys.stderr)
        return 2

    try:
        relevance_profile = RelevanceProfile.from_yaml(Path(args.relevance_profile))
    except ProfileError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    min_relevance = args.min_relevance if args.min_relevance is not None else relevance_profile.min_score

    client = VKClient(token=token, api_version=os.getenv("VK_API_VERSION", "5.199")) if token else None
    city_id = args.city_id
    if city_id is None and client is not None:
        try:
            city_id = resolve_city(client, args.city)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    elif city_id is None and args.city and args.no_api:
        print("--no-api with --city needs --city-id (or a token to resolve it).", file=sys.stderr)
        return 2

    print(f"Queries: {len(queries)}; city_id={city_id or 'any'}")
    searcher = VKCatalogSearcher(delay=args.delay)
    candidates = searcher.search_many(queries, city_id=city_id)
    print(f"Catalog candidates: {len(candidates)}")

    selected = prefilter(
        candidates,
        args.min_members,
        min_relevance,
        args.max_candidates,
        relevance_profile,
    )
    print(f"After name/category prefilter: {len(selected)}")

    rows: list[SearchRow] = []
    errors: list[str] = []
    for index, candidate in enumerate(selected, start=1):
        print(f"[{index}/{len(selected)}] {candidate.name} ({candidate.screen_name})")
        if args.no_api:
            queries = candidate.query.split(" | ")
            relevance = max(
                (
                    score_relevance(
                        candidate.name, candidate.category, "", query, relevance_profile
                    )
                    for query in queries
                ),
                key=lambda result: result.score,
            )
            final = float(relevance.score)
            verdict = "candidate"
            rows.append(SearchRow(candidate, relevance, None, final, verdict, ""))
            continue
        try:
            metrics, relevance, description = inspect_candidate(
                client, candidate, args.count, relevance_profile
            )
        except RuntimeError as exc:
            errors.append(f"{candidate.screen_name}: {exc}")
            continue
        final, verdict = decide(metrics.score, relevance, min_relevance)
        rows.append(SearchRow(candidate, relevance, metrics, final, verdict, description))

    order = {"recommended": 0, "borderline": 1, "candidate": 2, "reject": 3}
    rows.sort(key=lambda row: (order.get(row.verdict, 3), -row.final, -row.relevance.score))
    write_csv(rows, Path(args.output))

    for row in rows[:20]:
        metrics = row.activity
        activity = (
            f"activity={metrics.score} posts={metrics.posts} comments={metrics.total_comments} "
            f"avg={metrics.avg_comments} last={metrics.latest_post or 'n/a'}"
            if metrics
            else "activity=n/a"
        )
        print(
            f"[{row.verdict}] final={row.final} relevance={row.relevance.score} "
            f"{row.candidate.screen_name} | {row.candidate.name} | {activity}"
        )
        print(f"  {row.relevance.reasons}")

    if errors:
        print("\n=== API errors ===", file=sys.stderr)
        for message in errors:
            print(message, file=sys.stderr)
    counts = {
        label: sum(1 for row in rows if row.verdict == label)
        for label in ("recommended", "borderline", "candidate", "reject")
    }
    print(
        f"\nrecommended={counts['recommended']} borderline={counts['borderline']} "
        f"candidates={counts['candidate']} rejected={counts['reject']} errors={len(errors)}"
    )
    print(f"CSV: {args.output}")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
