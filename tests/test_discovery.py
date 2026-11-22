from pathlib import Path

from src.discovery import decide, prefilter, run_discovery
from src.group_ranking import evaluate_group
from src.group_relevance import RelevanceResult
from src.profiles import RelevanceProfile
from src.project import ProjectProfile
from src.vk_search import GroupCandidate, VKCatalogSearcher


def test_prefilter_keeps_only_relevant_candidates():
    profile = RelevanceProfile.from_yaml(
        Path(__file__).parents[1] / "projects" / "migration_georgia" / "relevance.yaml"
    )
    candidates = [
        GroupCandidate(1, "a", "Подслушано Тбилиси", "Общение", 1000, False, "Тбилиси"),
        GroupCandidate(2, "b", "Клуб рыбалки", "Хобби", 1000, False, "Тбилиси"),
    ]
    selected = prefilter(candidates, 0, 25, 10, profile)
    assert [candidate.group_id for candidate in selected] == [1]


def test_search_many_merges_duplicate_group_ids(monkeypatch):
    searcher = VKCatalogSearcher(delay=0)
    monkeypatch.setattr(
        searcher,
        "search",
        lambda query, city_id=None: [
            GroupCandidate(1, "same", "Подслушано Тбилиси", "Общение", 1000, False, query)
        ],
    )
    merged = searcher.search_many(["Тбилиси", "общение"], city_id=None)
    assert len(merged) == 1
    assert merged[0].query == "Тбилиси | общение"


def test_decide_rejects_low_relevance():
    final, verdict = decide(80, RelevanceResult(10, False, "", []), 25)
    assert verdict == "reject"


def test_run_discovery_continues_after_group_error(monkeypatch, capsys):
    fixture = Path(__file__).parent / "fixtures" / "project_minimal"
    profile = ProjectProfile.from_yaml(fixture / "project.yaml")
    candidates = [
        GroupCandidate(1, "bad", "Подслушано Берлин", "Общение", 1000, False, "Берлин"),
        GroupCandidate(2, "good", "Подслушано Берлин", "Общение", 1000, False, "Берлин"),
    ]
    monkeypatch.setattr(
        VKCatalogSearcher,
        "search_many",
        lambda self, queries, city_id=None, fallback_stems=(): candidates,
    )
    metrics = evaluate_group(
        "2",
        {"id": 2, "name": "Good", "screen_name": "good", "is_closed": 0, "members_count": 1000},
        [],
    )

    def fake_inspect(client, candidate, count, relevance_profile):
        if candidate.group_id == 1:
            raise RuntimeError("group unavailable")
        return metrics, RelevanceResult(80, False, "", []), ""

    monkeypatch.setattr("src.discovery.inspect_candidate", fake_inspect)
    rows = run_discovery(
        profile,
        queries=["Берлин"],
        min_relevance=0,
        token="test-token",
        output=None,
    )
    assert [row.candidate.group_id for row in rows] == [2]
    assert "group unavailable" in capsys.readouterr().out
