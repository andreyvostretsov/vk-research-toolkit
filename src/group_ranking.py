from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Iterable


@dataclass
class GroupMetrics:
    ref: str
    group_id: int
    name: str
    screen_name: str
    members_count: int
    is_closed: int
    posts: int
    posts_with_comments: int
    total_comments: int
    comment_share: float
    avg_comments: float
    latest_post: str
    days_since_last: int | None
    score: int
    verdict: str
    reasons: str

    def to_row(self) -> dict[str, Any]:
        return asdict(self)


def _post_timestamp(post: dict[str, Any]) -> int:
    try:
        return int(post.get("date", 0) or 0)
    except (TypeError, ValueError):
        return 0


def _comment_count(post: dict[str, Any]) -> int:
    comments = post.get("comments") or {}
    try:
        return int(comments.get("count", 0) or 0)
    except (TypeError, ValueError):
        return 0


def evaluate_group(
    ref: str,
    info: dict[str, Any],
    posts: Iterable[dict[str, Any]],
    now: datetime | None = None,
) -> GroupMetrics:
    """Score one VK community by recent comment activity.

    The score is a screening heuristic, not a measure of research quality.
    It rewards recency, a high share of posts with comments, and a high
    average number of comments per post.
    """
    current = now or datetime.now(timezone.utc)
    items = list(posts)
    posts_count = len(items)
    with_comments = sum(1 for post in items if _comment_count(post) > 0)
    total_comments = sum(_comment_count(post) for post in items)
    share = with_comments / posts_count if posts_count else 0.0
    average = total_comments / posts_count if posts_count else 0.0

    timestamps = [_post_timestamp(post) for post in items if _post_timestamp(post) > 0]
    latest_ts = max(timestamps) if timestamps else None
    latest_dt = (
        datetime.fromtimestamp(latest_ts, tz=timezone.utc) if latest_ts is not None else None
    )
    days_since_last = (
        max(0, (current - latest_dt).days) if latest_dt is not None else None
    )

    score = 0
    reasons: list[str] = []

    closed = int(info.get("is_closed", 0) or 0)
    if closed:
        score -= 100
        reasons.append("закрытая группа")
    else:
        reasons.append("публичная группа")

    if posts_count == 0:
        reasons.append("нет доступных постов")
    elif days_since_last is None:
        reasons.append("не удалось определить дату последнего поста")
    elif days_since_last <= 30:
        score += 30
        reasons.append("есть посты за последние 30 дней")
    elif days_since_last <= 90:
        score += 20
        reasons.append("последний пост 1-3 месяца назад")
    elif days_since_last <= 180:
        score += 10
        reasons.append("последний пост 3-6 месяцев назад")
    else:
        reasons.append("нет постов за последние 6 месяцев")

    if share >= 0.5:
        score += 30
        reasons.append("больше половины постов с комментариями")
    elif share >= 0.3:
        score += 20
        reasons.append("комментарии у 30-50% постов")
    elif share >= 0.15:
        score += 10
        reasons.append("комментарии у 15-30% постов")
    else:
        reasons.append("комментарии реже чем у 15% постов")

    if average >= 2:
        score += 20
        reasons.append("в среднем 2+ комментария на пост")
    elif average >= 1:
        score += 15
        reasons.append("в среднем 1+ комментарий на пост")
    elif average >= 0.5:
        score += 8
        reasons.append("в среднем 0.5-1 комментарий на пост")
    else:
        reasons.append("меньше 0.5 комментария на пост")

    members = int(info.get("members_count", 0) or 0)
    if members >= 10_000:
        score += 10
        reasons.append("10k+ участников")
    elif members >= 3_000:
        score += 7
        reasons.append("3k+ участников")
    elif members >= 1_000:
        score += 4
        reasons.append("1k+ участников")
    else:
        reasons.append("меньше 1k участников")

    if closed or posts_count == 0 or days_since_last is None or days_since_last > 180:
        verdict = "reject"
    elif share >= 0.3 and average >= 1:
        verdict = "recommended"
    elif share >= 0.15 and average >= 0.5:
        verdict = "borderline"
    else:
        verdict = "reject"

    return GroupMetrics(
        ref=ref,
        group_id=int(info.get("id", 0) or 0),
        name=str(info.get("name", "") or ""),
        screen_name=str(info.get("screen_name", "") or ""),
        members_count=members,
        is_closed=closed,
        posts=posts_count,
        posts_with_comments=with_comments,
        total_comments=total_comments,
        comment_share=round(share, 4),
        avg_comments=round(average, 2),
        latest_post=latest_dt.strftime("%d.%m.%Y") if latest_dt else "",
        days_since_last=days_since_last,
        score=max(0, min(100, score)),
        verdict=verdict,
        reasons="; ".join(reasons),
    )


def sort_metrics(rows: Iterable[GroupMetrics]) -> list[GroupMetrics]:
    order = {"recommended": 0, "borderline": 1, "reject": 2}
    return sorted(
        rows,
        key=lambda row: (
            order.get(row.verdict, 3),
            -row.score,
            -row.total_comments,
            row.name.lower(),
        ),
    )
