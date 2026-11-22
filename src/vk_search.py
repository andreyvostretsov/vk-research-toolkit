from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass
from typing import Iterable

import requests

CATALOG_URL = "https://vk.ru/groups"
SHOW_MORE_URL = "https://vk.ru/al_search.php"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


@dataclass
class GroupCandidate:
    group_id: int
    screen_name: str
    name: str
    category: str
    members_count: int
    is_closed: bool
    query: str = ""

    @property
    def url(self) -> str:
        return f"https://vk.com/{self.screen_name or 'club' + str(self.group_id)}"


def _strip_tags(value: str) -> str:
    value = re.sub(r"<[^>]+>", "", value)
    return html.unescape(value).replace("\xa0", " ").strip()


def _parse_members(value: str) -> int:
    digits = re.sub(r"\D", "", value)
    return int(digits) if digits else 0


def _parse_card(block: str) -> GroupCandidate | None:
    id_match = re.search(r'data-id="(\d+)"', block)
    if not id_match:
        return None

    href_match = re.search(r'<a href="/([A-Za-z0-9_.-]+)"', block)
    title_match = re.search(
        r'<div class="labeled title[^"]*">\s*<a[^>]*>(.*?)</a>', block, re.S
    )
    category_match = re.search(
        r'</a>\s*</div>\s*<div class="labeled ">(.*?)</div>', block, re.S
    )
    plain = _strip_tags(block)
    members_match = re.search(r"([\d\s]+)\s*подписчик", plain)

    return GroupCandidate(
        group_id=int(id_match.group(1)),
        screen_name=href_match.group(1) if href_match else f"club{id_match.group(1)}",
        name=_strip_tags(title_match.group(1)) if title_match else "",
        category=_strip_tags(category_match.group(1)) if category_match else "",
        members_count=_parse_members(members_match.group(1)) if members_match else 0,
        is_closed="Закрытое сообщество" in plain,
    )


def parse_search_page(page_html: str) -> list[GroupCandidate]:
    """Parse the server-rendered VK community catalog page."""
    parts = re.split(r'(?=<div class="groups_row search_row)', page_html)[1:]
    candidates: list[GroupCandidate] = []
    seen: set[int] = set()
    for block in parts:
        card = _parse_card(block)
        if card is None or card.group_id in seen:
            continue
        seen.add(card.group_id)
        candidates.append(card)
    return candidates


class VKCatalogSearcher:
    """Search public VK communities through the open catalog page.

    The official ``groups.search`` API method rejects service tokens. The
    public catalog (``/groups?act=catalog``) is server-rendered, needs no
    login, and returns up to 40 communities per keyword query.
    """

    def __init__(self, delay: float = 1.0, timeout: int = 30) -> None:
        self.delay = max(delay, 0.5)
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    def search(self, query: str, city_id: int | None = None) -> list[GroupCandidate]:
        params = {"act": "catalog", "c[q]": query}
        if city_id:
            params["c[city]"] = str(city_id)
        response = self.session.get(CATALOG_URL, params=params, timeout=self.timeout)
        response.raise_for_status()
        page = response.content.decode("cp1251", errors="replace")
        candidates = parse_search_page(page)
        for candidate in candidates:
            candidate.query = query
        time.sleep(self.delay)
        return candidates

    def search_many(
        self,
        queries: Iterable[str],
        city_id: int | None = None,
        fallback_stems: Iterable[str] = (),
    ) -> list[GroupCandidate]:
        stems = tuple(fallback_stems)
        merged: dict[int, GroupCandidate] = {}
        for query in queries:
            normalized = query.strip()
            if not normalized:
                continue
            found = self.search(normalized, city_id=city_id)
            if not found and city_id and any(
                stem in normalized.lower() for stem in stems
            ):
                # A query with an explicit place name can return zero with the
                # city filter because the community is not tagged with a city.
                # Retry wider; the relevance filter removes other regions.
                found = self.search(normalized, city_id=None)
            for candidate in found:
                existing = merged.get(candidate.group_id)
                if existing is None:
                    merged[candidate.group_id] = candidate
                elif normalized not in existing.query.split(" | "):
                    existing.query = (
                        f"{existing.query} | {normalized}" if existing.query else normalized
                    )
        return list(merged.values())
