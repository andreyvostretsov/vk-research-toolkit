from pathlib import Path

import pytest

from src.profiles import (
    Gazetteer,
    LabelSet,
    ProfileError,
    RelevanceProfile,
    SentimentLexicon,
)

FIXTURES = Path(__file__).parent / "fixtures" / "profiles"


def test_load_relevance_profile():
    profile = RelevanceProfile.from_yaml(FIXTURES / "relevance.yaml")
    assert [term.term for term in profile.include_terms] == ["переезд", "работа"]
    assert profile.exclude_terms == ("ресторан",)
    assert profile.geo_stems == ("берлин",)
    assert profile.wrong_place_markers[0].term == "тбилисск"
    assert profile.min_score == 25


def test_load_labelset():
    labels = LabelSet.from_yaml(FIXTURES / "labels.yaml")
    assert labels.name == "topic"
    assert labels.labels == ("pets", "finance")
    assert labels.keywords["pets"] == ("кошка", "собака")
    assert labels.default == "other"


def test_load_gazetteer():
    gazetteer = Gazetteer.from_yaml(FIXTURES / "gazetteer.yaml")
    entry = gazetteer.by_name("Berlin")
    assert entry is not None
    assert "берлин" in entry.aliases
    assert entry.type == "city"


def test_load_sentiment():
    lexicon = SentimentLexicon.from_yaml(FIXTURES / "sentiment.yaml")
    assert "класс" in lexicon.positive
    assert "ужасно" in lexicon.negative


def test_missing_file_raises_profile_error():
    with pytest.raises(ProfileError, match="not found"):
        LabelSet.from_yaml(FIXTURES / "missing.yaml")


def test_missing_name_raises(tmp_path):
    path = tmp_path / "labels.yaml"
    path.write_text(
        "labels:\n  pets: [кошка]\n",
        encoding="utf-8",
    )
    with pytest.raises(ProfileError, match="name"):
        LabelSet.from_yaml(path)
