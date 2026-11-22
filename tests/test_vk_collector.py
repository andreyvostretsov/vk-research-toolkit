from __future__ import annotations

from src.vk_collector import (
    GroupInfo,
    format_vk_datetime,
    normalize_comment,
    parse_group_ref,
    records_to_frames,
)


def test_parse_group_ref_accepts_url_and_at_name():
    assert parse_group_ref("https://vk.com/thailand_chat") == "thailand_chat"
    assert parse_group_ref("@thailand_chat") == "thailand_chat"
    assert parse_group_ref("-12345") == "12345"


def test_parse_group_ref_rejects_placeholder():
    try:
        parse_group_ref("https://vk.com/ГРУППА")
    except ValueError as exc:
        assert "Invalid VK group reference" in str(exc)
    else:
        raise AssertionError("placeholder should be rejected")


def test_format_vk_datetime_uses_tbilisi_offset():
    assert format_vk_datetime(1700000000) == "15.11.2023 02:13:20 +0400"


def test_format_vk_datetime_uses_requested_timezone():
    assert format_vk_datetime(1700000000, "UTC") == "14.11.2023 22:13:20 +0000"


def test_normalize_comment_uses_requested_timezone():
    group = GroupInfo(group_id=123, name="Test group", screen_name="test")
    post = {"id": 10, "text": "Post", "views": {"count": 100}}
    comment = {"id": 55, "from_id": 777, "date": 1700000000, "text": "Text"}
    row = normalize_comment(comment, group, post, "UTC")
    assert row["datetime"] == "14.11.2023 22:13:20 +0000"


def test_normalize_comment_keeps_reply_and_pseudonym():
    group = GroupInfo(group_id=123, name="Test group", screen_name="test")
    post = {"id": 10, "text": "Post", "views": {"count": 100}}
    comment = {
        "id": 55,
        "from_id": 777,
        "date": 1700000000,
        "text": "  Привет,\nкак дела?  ",
        "reply_to_comment": 54,
        "likes": {"count": 3},
    }
    row = normalize_comment(comment, group, post)
    assert row["author"] == "vk_user_777"
    assert row["comment"] == "Привет, как дела?"
    assert row["parent_id"] == 54
    assert row["likes"] == 3
    assert row["views"] == 100
    assert row["url"].endswith("wall-123_10?reply=55")


def test_records_to_frames_returns_pipeline_schema():
    group = GroupInfo(group_id=123, name="Test group", screen_name="test")
    post = {"id": 1, "text": "Post"}
    comment = {"id": 2, "from_id": 3, "date": 1700000000, "text": "Text"}
    full, pipeline = records_to_frames([normalize_comment(comment, group, post)])
    assert list(pipeline.columns) == ["datetime", "author", "group", "comment"]
    assert len(full) == 1
    assert full.loc[0, "group"] == "Test group"
