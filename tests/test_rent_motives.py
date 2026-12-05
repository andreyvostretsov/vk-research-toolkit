"""Флаг формата текста и разметка мотивов."""

from src.rent.motives import (
    FREE,
    OFFER,
    RESTRICTION,
    TEMPLATE,
    extract_motives,
    text_kind,
)


def test_portal_form_with_two_markers_is_template():
    post = "Сдам без посредников: 1-комнатная квартира, 32.2м² Цена: 24000 Адрес: Красноярск, Советский р-н"
    assert text_kind(post) == TEMPLATE


def test_three_field_markers_without_scaffold_is_template():
    post = "Район: Советский ☎ Звоните, WhatsApp 8-923-000-00-00"
    assert text_kind(post) == TEMPLATE


def test_human_written_ad_is_free():
    post = "Сдам однушку на Тельмана, 35 квадратов, 28 тысяч, рядом остановка и школа"
    assert text_kind(post) == FREE


def test_empty_text_is_free():
    assert text_kind("") == FREE
    assert text_kind(None) == FREE


def codes(hits):
    return {(hit.code, hit.polarity) for hit in hits}


def test_pets_offer_and_restriction_are_distinct():
    assert ("pets", OFFER) in codes(extract_motives("Можно с животными, доплата 1000"))
    assert ("pets", RESTRICTION) in codes(extract_motives("Сдаётся только без животных"))


def test_restriction_applies_to_both_nouns():
    hits = codes(extract_motives("Только семейной паре без детей и животных"))
    assert ("pets", RESTRICTION) in hits


def test_no_deposit_is_an_offer():
    assert ("no_deposit", OFFER) in codes(extract_motives("Сдам без залога и без комиссии"))


def test_renovation_needed_is_a_restriction():
    assert ("renovation", RESTRICTION) in codes(extract_motives("Квартира требует ремонта"))


def test_plain_renovation_is_an_offer():
    assert ("renovation", OFFER) in codes(extract_motives("Сделан хороший ремонт"))


def test_empty_text_has_no_hits():
    assert extract_motives("") == []
    assert extract_motives(None) == []


def test_school_and_park_are_codes():
    hits = codes(extract_motives("Рядом школа №10 и парк, остановка под окнами"))
    assert ("school", OFFER) in hits
    assert ("park", OFFER) in hits
    assert ("transport", OFFER) in hits
