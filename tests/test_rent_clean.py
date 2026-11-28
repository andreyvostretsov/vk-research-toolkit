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


def test_exact_duplicate_window_boundaries():
    within = pd.DataFrame(
        [
            _ad(1, "2024-01-01", "Сдам 1-к 38 м² 30 000"),
            _ad(2, "2024-01-31", "Сдам 1-к 38 м² 30 000"),
        ]
    )
    outside = pd.DataFrame(
        [
            _ad(1, "2024-01-01", "Сдам 1-к 38 м² 30 000"),
            _ad(2, "2024-02-01", "Сдам 1-к 38 м² 30 000"),
        ]
    )
    assert mark_duplicates(within).loc[1, "duplicate_of"] == 1
    assert pd.isna(mark_duplicates(outside).loc[1, "duplicate_of"])


def test_near_duplicate_window_boundaries():
    within = pd.DataFrame(
        [
            _ad(1, "2024-01-01", BASE_TEXT),
            _ad(2, "2024-01-15", BASE_TEXT + " свет"),
        ]
    )
    outside = pd.DataFrame(
        [
            _ad(1, "2024-01-01", BASE_TEXT),
            _ad(2, "2024-01-16", BASE_TEXT + " свет"),
        ]
    )
    assert mark_duplicates(within).loc[1, "duplicate_of"] == 1
    assert pd.isna(mark_duplicates(outside).loc[1, "duplicate_of"])


def test_build_ads_counts_dropped_flags():
    resolver = GeoResolver(streets={}, microdistricts={})
    posts = [
        {"post_id": 1, "group_id": -1, "date": "2024-01-01T10:00:00+07:00",
         "text": "Сдам 1-к 38 м², 30 000 в месяц"},
        {"post_id": 2, "group_id": -1, "date": "2024-01-02T10:00:00+07:00",
         "text": "Сниму 1-к до 30 000"},
        {"post_id": 3, "group_id": -1, "date": "2024-01-03T10:00:00+07:00",
         "text": "Продам 2-к 60 м², 6 500 000"},
        {"post_id": 4, "group_id": -1, "date": "2024-01-04T10:00:00+07:00",
         "text": "Сдам офис 100 м², 60 000"},
    ]
    stats = {}
    build_ads(posts, resolver, None, stats=stats)
    assert stats["dropped_is_demand"] == 1
    assert stats["dropped_is_sale"] == 1
    assert stats["dropped_is_commercial"] == 1
    assert stats["kept"] == 1


def test_build_ads_counts_geo_conflicts():
    resolver = GeoResolver(
        streets={}, microdistricts={"солнечный": "Советский"}
    )
    posts = [
        {"post_id": 1, "group_id": -1, "date": "2024-01-01T10:00:00+07:00",
         "text": "Сдам 1-к 38 м², Октябрьский р-н, мкр. Солнечный, 30 000 в месяц"},
    ]
    stats = {}
    build_ads(posts, resolver, None, stats=stats)
    assert stats["geo_conflicts"] == 1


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
