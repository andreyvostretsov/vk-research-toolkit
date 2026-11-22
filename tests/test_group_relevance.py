from __future__ import annotations

from src.group_relevance import score_relevance


def test_migration_discussion_is_relevant() -> None:
    result = score_relevance(
        "Подслушано Тбилиси",
        "Общение",
        "Здесь можно задать вопрос, получить совет и помочь другим.",
        "вопросы",
    )
    assert result.score >= 40
    assert not result.excluded


def test_restaurant_is_excluded() -> None:
    result = score_relevance(
        "Грузинский ресторан Тбилиси",
        "Кафе, ресторан",
        "Кухня и доставка",
        "Тбилиси",
    )
    assert result.excluded
    assert result.score == 0


def test_tourism_is_below_recommendation_threshold() -> None:
    result = score_relevance(
        "Грузия Тбилиси",
        "Туризм, путешествия",
        "Культура, кухня, традиции и путешествия",
        "Тбилиси",
    )
    assert result.score < 30


def test_generic_sports_group_is_not_relevant() -> None:
    result = score_relevance(
        "ФК Динамо Тбилиси",
        "Футбол",
        "Футбольный клуб",
        "Тбилиси",
    )
    assert result.score < 25


def test_krasnodar_stanitsa_is_excluded() -> None:
    result = score_relevance(
        "Подслушано Тбилисская",
        "Новости",
        "Станица Тбилисская, Краснодарский край",
        "Тбилиси",
    )
    assert result.excluded
