import pandas as pd

from src.rent.clean import build_ads, clean_ads, mark_duplicates, normalize_text
from src.rent.geo import GeoResolver


def test_normalize_text_strips_noise():
    assert normalize_text("СДАМ 1-к!!! тел. +7 (923) 111-22-33 https://vk.com/x") == "сдам 1-к"


def _ad(post_id, date, text, price=30000, area=38.0, rooms=1):
    return {
        "post_id": post_id,
        "date": date,
        "text": text,
        "price_rub": price,
        "area_m2": area,
        "rooms": rooms,
        "duplicate_of": None,
        "price_kind": "monthly",
        "segment": "apartment",
        "in_city": True,
    }


BASE_TEXT = "сдам однокомнатную квартиру на длительный срок улица ленина дом двенадцать"


def test_exact_duplicate_within_window():
    df = pd.DataFrame(
        [
            _ad(1, "2024-01-01", "Сдам 1-к 38 м² 30 000"),
            _ad(2, "2024-01-05", "Сдам 1-к 38 м² 30 000"),
            _ad(3, "2024-03-20", "Сдам 1-к 38 м² 30 000"),
        ]
    )
    result = mark_duplicates(df)
    assert result.loc[1, "duplicate_of"] == 1
    assert pd.isna(result.loc[2, "duplicate_of"])


def test_exact_duplicate_without_price_is_marked():
    nan = float("nan")
    df = pd.DataFrame(
        [
            _ad(1, "2024-01-01", "Разыгрываем бесплатный ранний доступ", price=nan, area=nan),
            _ad(2, "2024-01-03", "Разыгрываем бесплатный ранний доступ", price=nan, area=nan),
        ]
    )
    assert mark_duplicates(df).loc[1, "duplicate_of"] == 1


def test_near_duplicate_within_window():
    df = pd.DataFrame(
        [
            _ad(1, "2024-01-01", BASE_TEXT),
            _ad(2, "2024-01-05", BASE_TEXT + " свет"),
            _ad(3, "2024-03-20", BASE_TEXT + " свет"),
        ]
    )
    result = mark_duplicates(df)
    assert result.loc[1, "duplicate_of"] == 1
    assert pd.isna(result.loc[2, "duplicate_of"])


def test_near_duplicate_with_other_price_not_marked():
    df = pd.DataFrame(
        [
            _ad(1, "2024-01-01", BASE_TEXT, price=30000),
            _ad(2, "2024-01-05", BASE_TEXT + " свет", price=35000),
        ]
    )
    assert pd.isna(mark_duplicates(df).loc[1, "duplicate_of"])


def test_build_ads_parses_and_joins_geo():
    resolver = GeoResolver(streets={"ленина": "Центральный"}, microdistricts={})
    posts = [
        {
            "post_id": 10,
            "group_id": -1,
            "date": "2023-05-01T10:00:00+07:00",
            "text": "Сдам 1-к 38 м² на ул. Ленина, 30 000 в месяц",
            "url": "https://vk.com/wall-1_10",
        }
    ]
    df = build_ads(posts, resolver, None)
    row = df.iloc[0]
    assert row["price_rub"] == 30000 and row["district"] == "Центральный"
    assert row["rooms"] == 1 and row["post_id"] == 10
    assert row["month"] == "2023-05"


def test_clean_ads_drops_duplicates_rooms_daily_and_outside():
    df = pd.DataFrame(
        [
            _ad(1, "2024-01-01", "a"),
            _ad(2, "2024-01-02", "b"),
            _ad(3, "2024-01-03", "c"),
            _ad(4, "2024-01-04", "d"),
        ]
    )
    df.loc[1, "duplicate_of"] = 1
    df.loc[2, "segment"] = "room"
    df.loc[3, "price_kind"] = "daily"
    cleaned = clean_ads(df)
    assert list(cleaned["post_id"]) == [1]
