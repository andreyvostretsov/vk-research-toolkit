from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
import requests

API_URL = "https://api.vk.com/method/"
DEFAULT_API_VERSION = "5.199"


def _zone(value: str | ZoneInfo) -> ZoneInfo:
    if isinstance(value, ZoneInfo):
        return value
    try:
        return ZoneInfo(str(value))
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {value!r}") from exc


@dataclass
class GroupInfo:
    group_id: int
    name: str
    screen_name: str
    members_count: int | None = None


def parse_group_ref(value: str) -> str:
    """Accept a VK URL, @screen_name, numeric id, or plain screen name."""
    raw = value.strip()
    if not raw:
        raise ValueError("Empty group reference")
    if "://" in raw:
        path = urlparse(raw).path.strip("/")
        raw = path.split("/")[0] if path else raw
    raw = raw.lstrip("@")
    if raw.startswith("-"):
        raw = raw[1:]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", raw):
        raise ValueError(
            f"Invalid VK group reference: {value!r}. "
            "Use a real URL like https://vk.com/group_name, not a placeholder."
        )
    return raw


def format_vk_datetime(
    timestamp: int | float,
    timezone_name: str | ZoneInfo = "Asia/Tbilisi",
) -> str:
    """Convert a VK Unix timestamp (UTC) to the project's datetime format."""
    moment = datetime.fromtimestamp(int(timestamp), tz=timezone.utc).astimezone(
        _zone(timezone_name)
    )
    return moment.strftime("%d.%m.%Y %H:%M:%S %z")


def normalize_comment(
    comment: dict[str, Any],
    group: GroupInfo,
    post: dict[str, Any],
    timezone_name: str | ZoneInfo = "Asia/Tbilisi",
) -> dict[str, Any]:
    """Flatten one VK comment into the analysis schema."""
    post_id = int(post.get("id", 0))
    comment_id = int(comment.get("id", 0))
    parent = comment.get("reply_to_comment")
    if parent is None:
        stack = comment.get("parents_stack") or []
        parent = stack[0] if stack else None
    text = " ".join(str(comment.get("text", "")).split())
    return {
        "comment_id": comment_id,
        "post_id": post_id,
        "parent_id": int(parent) if parent else None,
        "datetime": format_vk_datetime(comment.get("date", 0), timezone_name),
        "author": f"vk_user_{comment.get('from_id', 'unknown')}",
        "group": group.name,
        "comment": text,
        "likes": int((comment.get("likes") or {}).get("count", 0) or 0),
        "views": int((post.get("views") or {}).get("count", 0) or 0),
        "post_text": str(post.get("text", "")),
        "url": f"https://vk.com/wall-{group.group_id}_{post_id}?reply={comment_id}",
    }


def records_to_frames(records: Iterable[dict[str, Any]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (full table, four-column pipeline table)."""
    rows = list(records)
    full_columns = [
        "comment_id",
        "post_id",
        "parent_id",
        "datetime",
        "author",
        "group",
        "comment",
        "likes",
        "views",
        "post_text",
        "url",
    ]
    pipeline_columns = ["datetime", "author", "group", "comment"]
    full = pd.DataFrame(rows, columns=full_columns)
    pipeline = full[pipeline_columns].copy() if not full.empty else pd.DataFrame(columns=pipeline_columns)
    return full, pipeline


class VKClient:
    def __init__(
        self,
        token: str,
        api_version: str = DEFAULT_API_VERSION,
        delay: float = 0.34,
        timeout: int = 30,
        timezone_name: str = "Asia/Tbilisi",
    ) -> None:
        if not token:
            raise ValueError("VK token is empty")
        self.token = token
        self.api_version = api_version
        self.delay = max(delay, 0.34)
        self.timeout = timeout
        self.timezone = _zone(timezone_name)
        self.session = requests.Session()

    def call(self, method: str, **params: Any) -> Any:
        payload = {**params, "access_token": self.token, "v": self.api_version}
        last_error: Exception | None = None
        for attempt in range(5):
            try:
                response = self.session.get(API_URL + method, params=payload, timeout=self.timeout)
                response.raise_for_status()
                data = response.json()
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                time.sleep(2 ** attempt)
                continue

            if "error" in data:
                error = data["error"]
                code = int(error.get("error_code", 0))
                message = error.get("error_msg", "unknown VK API error")
                if code == 6:  # too many requests per second
                    time.sleep(2 ** attempt)
                    continue
                raise RuntimeError(f"VK API {method} failed ({code}): {message}")
            time.sleep(self.delay)
            return data.get("response")
        raise RuntimeError(f"VK API {method} failed after retries: {last_error}")

    def get_group(self, ref: str) -> GroupInfo:
        payload = self.call(
            "groups.getById",
            group_id=ref,
            fields="description,members_count,activity,status,screen_name",
        )
        groups = payload.get("groups", []) if isinstance(payload, dict) else payload
        if not groups:
            raise RuntimeError(f"VK group not found: {ref}")
        group = groups[0]
        return GroupInfo(
            group_id=int(group["id"]),
            name=str(group.get("name") or group.get("screen_name") or ref),
            screen_name=str(group.get("screen_name") or ref),
            members_count=group.get("members_count"),
        )

    def iter_posts(
        self,
        group: GroupInfo,
        cutoff: datetime,
        max_posts: int,
    ):
        offset = 0
        collected = 0
        while collected < max_posts:
            response = self.call(
                "wall.get",
                owner_id=-group.group_id,
                count=min(100, max_posts - collected),
                offset=offset,
                filter="all",
            )
            items = response.get("items", []) if isinstance(response, dict) else []
            if not items:
                break
            for post in items:
                created = datetime.fromtimestamp(int(post.get("date", 0)), tz=timezone.utc)
                if created < cutoff and not post.get("is_pinned"):
                    return
                yield post
                collected += 1
                if collected >= max_posts:
                    return
            offset += len(items)
            if offset >= int(response.get("count", 0)):
                break

    def iter_comments(self, group: GroupInfo, post: dict[str, Any]):
        total = int((post.get("comments") or {}).get("count", 0) or 0)
        offset = 0
        while offset < total:
            response = self.call(
                "wall.getComments",
                owner_id=-group.group_id,
                post_id=int(post["id"]),
                count=100,
                offset=offset,
                sort="asc",
                extended=0,
                thread_items_count=10,
            )
            items = response.get("items", []) if isinstance(response, dict) else []
            if not items:
                break
            for comment in items:
                yield comment
            offset += len(items)
            if len(items) < 100:
                break


def collect_group(
    client: VKClient,
    group_ref: str,
    months: int,
    max_posts: int,
    raw_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    group = client.get_group(group_ref)
    cutoff = datetime.now(timezone.utc) - timedelta(days=30 * months)
    records: list[dict[str, Any]] = []
    posts: list[dict[str, Any]] = []
    posts_seen = 0
    comments_seen = 0
    errors: list[str] = []

    for post in client.iter_posts(group, cutoff=cutoff, max_posts=max_posts):
        posts_seen += 1
        posts.append(post)
        try:
            for comment in client.iter_comments(group, post):
                records.append(normalize_comment(comment, group, post, client.timezone))
                comments_seen += 1
        except RuntimeError as exc:
            errors.append(f"post {post.get('id')}: {exc}")

    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in group.screen_name)
    target = raw_dir / safe_name
    target.mkdir(parents=True, exist_ok=True)
    (target / "posts.json").write_text(
        json.dumps(
            {"group": group.__dict__, "posts_seen": posts_seen, "posts": posts},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (target / "comments.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in records),
        encoding="utf-8",
    )
    log = {
        "group": group.__dict__,
        "months": months,
        "cutoff_utc": cutoff.isoformat(),
        "max_posts": max_posts,
        "posts_seen": posts_seen,
        "comments_seen": comments_seen,
        "errors": errors,
    }
    return records, log


def write_outputs(
    records: list[dict[str, Any]],
    logs: list[dict[str, Any]],
    output_dir: Path,
    raw_dir: Path,
) -> dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    full, pipeline = records_to_frames(records)
    full_path = output_dir / "vk_comments_full.csv"
    pipeline_path = output_dir / "vk_comments.csv"
    full.to_csv(full_path, index=False, encoding="utf-8")
    pipeline.to_csv(pipeline_path, index=False, encoding="utf-8")
    (output_dir / "collection_log.json").write_text(
        json.dumps(
            {
                "collected_at": datetime.now(timezone.utc).isoformat(),
                "records": len(records),
                "groups": logs,
                "raw_dir": str(raw_dir),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"full": str(full_path), "pipeline": str(pipeline_path)}
