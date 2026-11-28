"""Сбор постов со стены группы в компактный JSONL с докачкой по смещению."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from .config import RentConfig


@dataclass(frozen=True)
class CollectResult:
    group: str
    posts: int
    oldest: date | None
    newest: date | None


def _safe_name(screen: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in screen)


def _local(moment: datetime, zone: ZoneInfo) -> datetime:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(zone)


def _row(post: dict[str, Any], screen: str, group_id: int, zone: ZoneInfo) -> dict[str, Any]:
    created = _local(datetime.fromtimestamp(int(post.get("date", 0)), tz=timezone.utc), zone)
    post_id = int(post.get("id", 0))
    return {
        "post_id": post_id,
        "group_id": group_id,
        "group_screen": screen,
        "date": created.isoformat(),
        "text": str(post.get("text") or ""),
        "url": f"https://vk.com/wall-{group_id}_{post_id}",
        "comments_count": int((post.get("comments") or {}).get("count", 0) or 0),
        "is_pinned": int(post.get("is_pinned", 0) or 0),
        "marked_as_ads": int(post.get("marked_as_ads", 0) or 0),
    }


def _read_rows(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def read_posts(raw_dir: Path) -> list[dict[str, Any]]:
    """Прочитать собранные посты из всех `*.jsonl` каталога."""
    if not raw_dir.is_dir():
        return []
    posts: list[dict[str, Any]] = []
    for path in sorted(raw_dir.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                posts.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return posts


def _read_meta(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _repair_tail(path: Path) -> None:
    """Убрать недописанную строку: иначе следующая страница склеится с обрывком."""
    if not path.is_file() or path.stat().st_size == 0:
        return
    with path.open("rb+") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(max(0, size - 1_000_000))
        chunk = handle.read()
        cut = chunk.rfind(b"\n")
        if cut == len(chunk) - 1:
            return
        keep = size - len(chunk) + cut + 1
        handle.truncate(keep)


def _write_rows(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text(text + ("\n" if text else ""), encoding="utf-8")


def _append_rows(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    """Дописать страницу в конец файла: перезапись всего JSONL делает сбор квадратичным."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    if not text:
        return
    _repair_tail(path)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(text + "\n")


def _collect_group(
    config: RentConfig,
    client: Any,
    ref: str,
    zone: ZoneInfo,
    *,
    refresh: bool,
    max_posts: int,
    page_size: int,
    optional: bool,
) -> CollectResult:
    try:
        group = client.get_group(ref)
    except RuntimeError as exc:
        raise RuntimeError(f"{ref}: {exc}") from exc

    screen = _safe_name(str(getattr(group, "screen_name", ref) or ref))
    path = config.raw_dir / f"{screen}.jsonl"
    meta_path = config.raw_dir / f"{screen}.meta.json"
    if refresh:
        for stale in (path, meta_path):
            if stale.exists():
                stale.unlink()

    # Клиент может отдать id группы как положительным, так и уже отрицательным.
    owner_id = -abs(int(group.group_id))

    _repair_tail(path)
    rows = _read_rows(path)
    known_ids = {row.get("post_id") for row in rows}
    previous = _read_meta(meta_path)
    # Смещение стены нельзя выводить из числа строк: посты вне периода и закреплённые
    # пропускаются, но занимают место на стене. Храним, сколько позиций уже прочитано.
    offset = int(previous.get("offset") or len(rows))
    consumed = offset

    while offset < max_posts:
        try:
            response = client.call(
                "wall.get",
                owner_id=owner_id,
                count=page_size,
                offset=offset,
                filter="all",
            )
        except RuntimeError as exc:
            raise RuntimeError(f"{ref}: {exc}") from exc

        items = (response or {}).get("items") or []
        if not items:
            break

        fresh: list[dict[str, Any]] = []
        reached_start = False
        for post in items:
            created = _local(
                datetime.fromtimestamp(int(post.get("date", 0)), tz=timezone.utc), zone
            )
            if post.get("is_pinned"):
                continue
            if created.date() < config.period.start:
                reached_start = True
                continue
            if created.date() > config.period.end:
                continue
            row = _row(post, screen, int(group.group_id), zone)
            if row["post_id"] in known_ids:
                continue
            known_ids.add(row["post_id"])
            fresh.append(row)

        if fresh:
            rows.extend(fresh)
            _append_rows(path, fresh)
        if reached_start:
            consumed = offset + len(items)
            break

        offset += len(items)
        consumed = offset
        if offset >= int((response or {}).get("count") or 0):
            break

    dates = sorted(
        datetime.fromisoformat(row["date"]).date()
        for row in rows
        if row.get("date")
    )
    meta = {
        "screen": screen,
        "group_id": int(group.group_id),
        "count": len(rows),
        "offset": consumed,
        "oldest_date": dates[0].isoformat() if dates else None,
        "newest_date": dates[-1].isoformat() if dates else None,
        "oldest_post_id": rows[0].get("post_id") if rows else None,
        "optional": optional,
    }
    (config.raw_dir / f"{screen}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return CollectResult(
        group=ref,
        posts=len(rows),
        oldest=dates[0] if dates else None,
        newest=dates[-1] if dates else None,
    )


def collect_posts(
    config: RentConfig,
    client: Any,
    *,
    refresh: bool = False,
    max_posts: int = 300000,
    page_size: int = 100,
    include_optional: bool = True,
) -> list[CollectResult]:
    """Собрать стены групп в `raw_dir`. Повторный запуск докачивает пропущенное."""
    zone = ZoneInfo(config.timezone)
    config.raw_dir.mkdir(parents=True, exist_ok=True)

    plan: list[tuple[str, bool]] = [(ref, False) for ref in config.groups]
    if include_optional:
        plan.extend((ref, True) for ref in config.optional_groups)

    results: list[CollectResult] = []
    for ref, optional in plan:
        results.append(
            _collect_group(
                config,
                client,
                ref,
                zone,
                refresh=refresh,
                max_posts=max_posts,
                page_size=page_size,
                optional=optional,
            )
        )
    return results
