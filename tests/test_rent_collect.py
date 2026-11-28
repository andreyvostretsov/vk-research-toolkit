import json
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from src.rent.collect import collect_posts, read_posts
from src.rent.config import load_rent_config

FIXTURE = "tests/fixtures/rent/rent.yaml"


def test_read_posts_skips_blank_and_broken_lines(tmp_path):
    (tmp_path / "a.jsonl").write_text(
        '{"post_id": 1}\n\n{ broken\n{"post_id": 2}\n', encoding="utf-8"
    )
    (tmp_path / "b.jsonl").write_text('{"post_id": 3}\n', encoding="utf-8")
    posts = read_posts(tmp_path)
    assert [post["post_id"] for post in posts] == [1, 2, 3]


def test_read_posts_returns_empty_for_missing_dir(tmp_path):
    assert read_posts(tmp_path / "nope") == []


class FakeClient:
    def __init__(self, pages, group_id=-10):
        self.pages = pages
        self.group_id = group_id
        self.calls = []

    def get_group(self, ref):
        return SimpleNamespace(group_id=self.group_id, screen_name=ref, name="Test")

    def call(self, method, **params):
        self.calls.append(dict(params))
        return {"count": 999, "items": self.pages.get(params["offset"], [])}


def _post(i, when):
    return {
        "id": i,
        "date": int(when.timestamp()),
        "text": f"Сдам 1-к {i}",
        "comments": {"count": 0},
        "is_pinned": 0,
        "marked_as_ads": 0,
    }


def _cfg(tmp_path):
    return replace(load_rent_config(FIXTURE), raw_dir=tmp_path)


def test_writes_jsonl_and_meta_and_stops_at_cutoff(tmp_path):
    cfg = _cfg(tmp_path)
    client = FakeClient(
        {
            0: [_post(3, datetime(2026, 10, 1, tzinfo=timezone.utc))],
            100: [_post(2, datetime(2021, 9, 1, tzinfo=timezone.utc))],
        }
    )
    results = collect_posts(cfg, client)
    assert results[0].posts == 1
    lines = (tmp_path / "besposrednika_krsk.jsonl").read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[0])
    assert row["post_id"] == 3 and row["group_screen"] == "besposrednika_krsk"
    meta = json.loads((tmp_path / "besposrednika_krsk.meta.json").read_text(encoding="utf-8"))
    assert meta["count"] == 1 and meta["oldest_date"].startswith("2026-10-01")


def test_resume_starts_after_collected_rows(tmp_path):
    cfg = _cfg(tmp_path)
    first = FakeClient(
        {
            0: [
                _post(5, datetime(2026, 10, 1, tzinfo=timezone.utc)),
                _post(4, datetime(2026, 9, 1, tzinfo=timezone.utc)),
            ]
        }
    )
    collect_posts(cfg, first)
    second = FakeClient({2: [_post(6, datetime(2026, 10, 2, tzinfo=timezone.utc))]})
    collect_posts(cfg, second)
    offsets = [call["offset"] for call in second.calls if call.get("owner_id") == -10]
    assert offsets[0] == 2
    ids = sorted(
        json.loads(line)["post_id"]
        for line in (tmp_path / "besposrednika_krsk.jsonl").read_text(encoding="utf-8").splitlines()
    )
    assert ids == [4, 5, 6]


def test_resume_skips_consumed_offsets_even_when_posts_were_out_of_period(tmp_path):
    cfg = _cfg(tmp_path)
    first = FakeClient(
        {
            0: [
                _post(9, datetime(2026, 11, 5, tzinfo=timezone.utc)),
                _post(5, datetime(2026, 10, 1, tzinfo=timezone.utc)),
                _post(4, datetime(2026, 9, 1, tzinfo=timezone.utc)),
            ]
        }
    )
    collect_posts(cfg, first)
    meta = json.loads((tmp_path / "besposrednika_krsk.meta.json").read_text(encoding="utf-8"))
    assert meta["count"] == 2 and meta["offset"] == 3

    second = FakeClient({3: [_post(3, datetime(2026, 8, 1, tzinfo=timezone.utc))]})
    collect_posts(cfg, second)
    offsets = [call["offset"] for call in second.calls if call.get("owner_id") == -10]
    assert offsets[0] == 3
    ids = [
        json.loads(line)["post_id"]
        for line in (tmp_path / "besposrednika_krsk.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert ids == [5, 4, 3]


def test_rerun_does_not_duplicate_posts(tmp_path):
    cfg = _cfg(tmp_path)
    pages = {
        0: [
            _post(9, datetime(2026, 11, 5, tzinfo=timezone.utc)),
            _post(5, datetime(2026, 10, 1, tzinfo=timezone.utc)),
        ]
    }
    collect_posts(cfg, FakeClient(pages))
    collect_posts(cfg, FakeClient(pages))
    ids = [
        json.loads(line)["post_id"]
        for line in (tmp_path / "besposrednika_krsk.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert sorted(ids) == [5]


def test_append_repairs_truncated_line(tmp_path):
    cfg = _cfg(tmp_path)
    path = tmp_path / "besposrednika_krsk.jsonl"
    row = {
        "post_id": 5,
        "group_id": -10,
        "group_screen": "besposrednika_krsk",
        "date": "2026-10-01T00:00:00+07:00",
        "text": "Сдам",
        "url": "",
    }
    path.write_text(json.dumps(row, ensure_ascii=False) + '\n{"post_id": 4, "gro', encoding="utf-8")

    client = FakeClient({1: [_post(3, datetime(2026, 9, 1, tzinfo=timezone.utc))]})
    collect_posts(cfg, client)
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    assert [item["post_id"] for item in rows] == [5, 3]


def test_empty_page_does_not_raise(tmp_path):
    cfg = _cfg(tmp_path)
    client = FakeClient(
        {0: [_post(3, datetime(2026, 10, 1, tzinfo=timezone.utc))], 100: []}
    )
    results = collect_posts(cfg, client)
    assert results[0].posts == 1


def test_client_error_mentions_group(tmp_path):
    class Broken(FakeClient):
        def call(self, method, **params):
            raise RuntimeError("VK error 6: too many requests")

    cfg = _cfg(tmp_path)
    with pytest.raises(RuntimeError, match="besposrednika_krsk"):
        collect_posts(cfg, Broken({}))
