"""Флаг формата текста, разметка мотивов и доли по районам."""

import pandas as pd
import pytest

from src.rent.motives import (
    FREE,
    OFFER,
    RESTRICTION,
    TEMPLATE,
    extract_motives,
    motive_index,
    motive_matrix,
    motive_shares,
    text_kind,
    wilson_interval,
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


def test_missing_value_is_free():
    """pandas 3 читает текстовую колонку как str с pd.NA, а не как float NaN."""
    assert text_kind(pd.NA) == FREE
    assert extract_motives(pd.NA) == []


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


def frame():
    return pd.DataFrame(
        {
            "district": ["А", "А", "Б", "Б"],
            "text": [
                "рядом школа и парк",
                "рядом школа, без животных",
                "тихий двор",
                "сдам без посредников Цена: 20000 Адрес: Мира",
            ],
        }
    )


def test_wilson_interval_bounds():
    lo, hi = wilson_interval(5, 10)
    assert 0.2 < lo < 0.5
    assert 0.5 < hi < 0.8
    assert wilson_interval(0, 0) == (0.0, 0.0)


def test_shares_use_free_texts_only():
    shares = motive_shares(frame(), min_n=1)
    letters = set(shares["district"])
    assert letters == {"А", "Б"}
    a = shares[(shares["district"] == "А") & (shares["code"] == "school")].iloc[0]
    assert a["n_ads"] == 2
    assert a["n_hits"] == 2
    assert a["share"] == 1.0


def test_thin_district_is_marked():
    shares = motive_shares(frame(), min_n=3)
    assert shares["thin"].all()


def test_matrix_is_district_by_code():
    matrix = motive_matrix(motive_shares(frame(), min_n=1))
    assert list(matrix.index) == ["А", "Б"]
    assert "school" in matrix.columns


def test_missing_district_is_skipped():
    frame = pd.DataFrame({"district": ["А", None], "text": ["рядом школа", "рядом парк"]})
    shares = motive_shares(frame, min_n=1)
    assert list(shares["district"].unique()) == ["А"]
    assert int(shares["n_ads"].max()) == 1


def test_index_compares_district_with_city():
    index = motive_index(motive_shares(frame(), min_n=1))
    school = index[index["code"] == "school"].set_index("district")["index"]
    assert school["А"] == pytest.approx(1.5)  # 1.0 в А против 2/3 по городу
    assert school["Б"] == 0.0
    yard = index[index["code"] == "quiet_yard"].set_index("district")["index"]
    assert yard["Б"] == pytest.approx(3.0)  # 1.0 в Б против 1/3 по городу
