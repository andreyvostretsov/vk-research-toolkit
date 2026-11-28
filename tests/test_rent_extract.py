import pytest

from src.rent.extract import parse_ad


@pytest.mark.parametrize(
    "text, price, kind, inferred, area, rooms",
    [
        ("Сдам 1-к квартиру 38 м² за 30 000 руб. в месяц", 30000, "monthly", False, 38, 1),
        ("Студия 25 кв.м, 25 000 ₽", 25000, "monthly", True, 25, 0),
        ("Сдам 2-к 54 м², 45 000 в месяц, посуточно 3 000", 45000, "monthly", False, 54, 2),
        ("Сдам комнату 12 м², 11 500", 11500, "monthly", True, 12, -1),
        ("Аренда 30к, 1 комнатная, 40 кВ/м", 30000, "monthly", True, 40, 1),
        ("Трёшка 70 квадратов, цена 55 000", 55000, "monthly", True, 70, 3),
        ("Без цены, 2-к квартира 60 м²", None, "unknown", False, 60, 2),
    ],
)
def test_price_area_rooms(text, price, kind, inferred, area, rooms):
    ad = parse_ad(text)
    assert (ad.price_rub, ad.price_kind, ad.price_inferred, ad.area_m2, ad.rooms) == (
        price,
        kind,
        inferred,
        area,
        rooms,
    )


def test_daily_only_goes_to_daily_field():
    ad = parse_ad("Посуточно 2 700 р./сут., студия 30 м²")
    assert ad.price_kind == "daily" and ad.is_daily is True
    assert ad.price_rub is None and ad.price_daily_rub == 2700


def test_two_prices_monthly_wins():
    ad = parse_ad("Сдам 2-к 54 м², 45 000 в месяц, посуточно 3 000")
    assert (ad.price_rub, ad.price_daily_rub, ad.price_kind) == (45000, 3000, "monthly")


def test_room_segment():
    assert parse_ad("Сдам комнату 12 м², 11 500").segment == "room"


def test_flags():
    text = "Собственник, не агентство. Сдам 1-к, всё включено, залог 5 000, 30 000 в месяц"
    ad = parse_ad(text)
    assert ad.owner_claim and not ad.agent_claim and ad.utilities_included and ad.deposit
    assert parse_ad("Агентство, комиссия 50%, 1-к 30 000").agent_claim
    assert parse_ad("Сдам офис 100 м², 60 000").is_commercial
    assert parse_ad("Продам 2-к 60 м², 6 500 000").is_sale
    assert parse_ad("Сниму 1-к до 30 000").is_demand


def test_confidence():
    assert parse_ad("Сдам 1-к 38 м², 30 000 в месяц").parse_confidence == "high"
    assert parse_ad("Сдам 1-к, 30 000 в месяц").parse_confidence == "medium"
    assert parse_ad("Сдам квартиру, звоните").parse_confidence == "low"
