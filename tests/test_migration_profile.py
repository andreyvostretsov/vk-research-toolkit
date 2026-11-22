from pathlib import Path

from src.profiles import Gazetteer, LabelSet, RelevanceProfile, SentimentLexicon

PROJECT = Path(__file__).parents[1] / "projects" / "migration_georgia"


def test_migration_labelset_matches_old_taxonomy():
    labels = LabelSet.from_yaml(PROJECT / "labels.yaml")
    assert labels.name == "driver"
    assert len(labels.labels) == 11
    assert labels.default == "unclear"
    assert "внж" in labels.keywords["visa/legal"]


def test_migration_gazetteer_has_tbilisi():
    gazetteer = Gazetteer.from_yaml(PROJECT / "gazetteer.yaml")
    entry = gazetteer.by_name("Tbilisi")
    assert entry is not None
    assert "тбилиси" in entry.aliases
    assert len(gazetteer.entries) >= 50


def test_migration_relevance_has_exclusions():
    profile = RelevanceProfile.from_yaml(PROJECT / "relevance.yaml")
    assert "ресторан" in profile.exclude_terms
    assert "тбилис" in profile.geo_stems


def test_migration_sentiment_has_russian_words():
    lexicon = SentimentLexicon.from_yaml(PROJECT / "sentiment.yaml")
    assert "спасибо" in lexicon.positive
    assert "проблема" in lexicon.negative


def test_queries_file_has_15_queries():
    lines = [
        line.strip()
        for line in (PROJECT / "queries.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert len(lines) == 15
    assert "ВНЖ Грузия" in lines
