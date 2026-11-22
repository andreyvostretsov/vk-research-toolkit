from __future__ import annotations

from datetime import datetime, timezone

from src.group_ranking import evaluate_group


def post(days_ago: int, comments: int) -> dict:
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    return {
        "date": int(now.timestamp()) - days_ago * 86400,
        "comments": {"count": comments},
    }


def test_active_group_is_recommended() -> None:
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    posts = [post(1, 2), post(2, 1), post(3, 0), post(4, 3), post(5, 0)]
    row = evaluate_group(
        "vk.com/active",
        {"id": 1, "name": "Active", "screen_name": "active", "members_count": 5000, "is_closed": 0},
        posts,
        now=now,
    )
    assert row.verdict == "recommended"
    assert row.posts_with_comments == 3
    assert row.total_comments == 6
    assert row.avg_comments == 1.2


def test_old_group_is_rejected() -> None:
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    posts = [post(250, 4), post(251, 3), post(252, 1)]
    row = evaluate_group(
        "vk.com/old",
        {"id": 2, "name": "Old", "screen_name": "old", "members_count": 5000, "is_closed": 0},
        posts,
        now=now,
    )
    assert row.verdict == "reject"
    assert "нет постов за последние 6 месяцев" in row.reasons


def test_closed_group_is_rejected() -> None:
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    posts = [post(1, 5), post(2, 5)]
    row = evaluate_group(
        "vk.com/closed",
        {"id": 3, "name": "Closed", "screen_name": "closed", "members_count": 5000, "is_closed": 1},
        posts,
        now=now,
    )
    assert row.verdict == "reject"
    assert "закрытая группа" in row.reasons


def test_no_posts_is_rejected() -> None:
    row = evaluate_group(
        "vk.com/empty",
        {"id": 4, "name": "Empty", "screen_name": "empty", "members_count": 5000, "is_closed": 0},
        [],
    )
    assert row.verdict == "reject"
    assert row.posts == 0
