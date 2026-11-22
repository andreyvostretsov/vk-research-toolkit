from __future__ import annotations

from src.vk_search import GroupCandidate, VKCatalogSearcher, parse_search_page

SAMPLE = """
<div id="results">
  <div class="groups_row search_row clear_fix" data-id="1" data-sec="groups">
    <div class="info">
      <div class="labeled title verified_label"><a href="/tbilisi">Тбилиси</a></div>
      <div class="labeled ">Туризм, путешествия</div>
      <div class="labeled labeled_link">11&nbsp;228 подписчиков</div>
    </div>
  </div>
  <div class="groups_row search_row clear_fix" data-id="2" data-sec="groups">
    <div class="info">
      <div class="labeled title"><a href="/overheard_tbilisi">Подслушано <em class="highlight">Тбилиси</em></a></div>
      <div class="labeled ">Общение</div>
      <div class="labeled labeled_link">11 687 подписчиков</div>
      <div>Закрытое сообщество</div>
    </div>
  </div>
  <div class="groups_row search_row clear_fix" data-id="1" data-sec="groups">
    <div class="info"><div class="labeled title"><a href="/duplicate">Дубликат</a></div></div>
  </div>
</div>
"""


def test_parse_search_page_extracts_cards() -> None:
    candidates = parse_search_page(SAMPLE)
    assert len(candidates) == 2
    first, second = candidates
    assert first.group_id == 1
    assert first.screen_name == "tbilisi"
    assert first.name == "Тбилиси"
    assert first.category == "Туризм, путешествия"
    assert first.members_count == 11228
    assert first.is_closed is False
    assert second.name == "Подслушано Тбилиси"
    assert second.members_count == 11687
    assert second.is_closed is True


def test_parse_empty_page() -> None:
    assert parse_search_page("<html></html>") == []


def test_search_many_retries_geo_query_without_city(monkeypatch) -> None:
    searcher = VKCatalogSearcher(delay=0)
    calls: list[int | None] = []

    def fake_search(query: str, city_id: int | None = None):
        calls.append(city_id)
        if city_id is None:
            return [GroupCandidate(1, "berlin", "Берлин", "Общение", 1000, False, query)]
        return []

    monkeypatch.setattr(searcher, "search", fake_search)
    merged = searcher.search_many(["Берлин"], city_id=123, fallback_stems=("берлин",))
    assert [candidate.group_id for candidate in merged] == [1]
    assert calls == [123, None]
