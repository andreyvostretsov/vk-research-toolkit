from pathlib import Path

import pytest

from src.group_relevance import score_relevance
from src.profiles import RelevanceProfile

MIGRATION = Path(__file__).parents[1] / "projects" / "migration_georgia"


@pytest.fixture(scope="module")
def profile():
    return RelevanceProfile.from_yaml(MIGRATION / "relevance.yaml")


def test_migration_discussion_is_relevant(profile):
    result = score_relevance(
        "Подслушано Тбилиси",
        "Общение",
        "Здесь можно задать вопрос, получить совет и помочь другим.",
        "вопросы",
        profile,
    )
    assert result.score >= 40
    assert not result.excluded


def test_restaurant_is_excluded(profile):
    result = score_relevance(
        "Грузинский ресторан Тбилиси", "Кафе, ресторан", "Кухня и доставка", "Тбилиси", profile
    )
    assert result.excluded
    assert result.score == 0


def test_tourism_is_below_recommendation_threshold(profile):
    result = score_relevance(
        "Грузия Тбилиси", "Туризм, путешествия", "Культура, кухня, традиции", "Тбилиси", profile
    )
    assert result.score < 30


def test_generic_sports_group_is_not_relevant(profile):
    result = score_relevance("ФК Динамо Тбилиси", "Футбол", "Футбольный клуб", "Тбилиси", profile)
    assert result.score < 25


def test_krasnodar_stanitsa_is_excluded(profile):
    result = score_relevance(
        "Подслушано Тбилисская", "Новости", "Станица Тбилисская, Краснодарский край", "Тбилиси", profile
    )
    assert result.excluded


def test_custom_profile_has_its_own_exclusions(tmp_path):
    path = tmp_path / "relevance.yaml"
    path.write_text(
        "include: [[рыбалка, 10]]\n"
        "exclude: [рыбалка]\n"
        "geo_stems: []\n"
        "geo_query_terms: []\n"
        "category_penalties: []\n"
        "soft_penalties: []\n"
        "wrong_place_markers: []\n",
        encoding="utf-8",
    )
    custom = RelevanceProfile.from_yaml(path)
    result = score_relevance("Клуб рыбалки", "Хобби", "", "рыбалка", custom)
    assert result.excluded
