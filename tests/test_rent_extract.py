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


def test_kitchen_area_is_not_living_area():
    ad = parse_ad("Сдается однокомнатная квартира. Кухня-9м, комната 20м, цена 25000 в месяц")
    assert (ad.area_m2, ad.rooms) == (20, 1)


def test_area_after_kitchen_in_list_is_kept():
    ad = parse_ad("Сдаем студию. Есть мебель на кухне, 18 кв.м., 2 этаж, 21000 в месяц")
    assert ad.area_m2 == 18


def test_room_in_shared_flat_is_not_rooms_count():
    ad = parse_ad(
        "Сдам КОМНАТУ девушке. Комната 12 кв. метров в 3-х комнатной квартире, этаж 4/5."
    )
    assert ad.rooms == -1


def test_rooms_from_word_forms():
    assert parse_ad("Сдам однокомнатную квартиру, 32 м², 20500 рублей в месяц").rooms == 1
    assert parse_ad("Сдам двухкомнатную квартиру, 54 м², 40000").rooms == 2
    assert parse_ad("Сдам трёхкомнатную квартиру, 70 м², 50000").rooms == 3


def test_area_without_square_unit():
    ad = parse_ad("Сдаю квартиру на Вавилова 96. 34м, 2 этаж. Цена 23000")
    assert ad.area_m2 == 34


def test_flat_without_room_count_is_apartment():
    ad = parse_ad("Сдаётся шикарная квартира на Взлетке, площадь 57 кв.м, 40000")
    assert (ad.segment, ad.rooms) == ("apartment", None)


def test_nearby_shops_are_not_commercial():
    ad = parse_ad("Сдам гостинку-студию, рядом магазины и парк, детский сад во дворе")
    assert ad.is_commercial is False


def test_rooms_with_h_suffix():
    ad = parse_ad("Сдам 2-х комнатную квартиру, Судостроительная, 31Д, 32000 в месяц")
    assert ad.rooms == 2


def test_price_marker_beats_month_marker():
    ad = parse_ad(
        "Цена: 19000 Адрес: Красноярск, скидка 7000р за 11й месяц проживания. Залог 19000р"
    )
    assert ad.price_rub == 19000


def test_room_template_wins_over_later_studio_word():
    ad = parse_ad(
        "Сдам без посредников: комната, 14м² Цена: 13000 "
        "Сдам в хорошей инфраструктуре гостинку 14 кВ.м, джамбульская 2"
    )
    assert ad.rooms == -1


def test_two_prices_without_month_marker():
    ad = parse_ad("Сдам 2-к 54 м², 45 000, посуточно 3 000")
    assert (ad.price_rub, ad.price_daily_rub, ad.price_kind) == (45000, 3000, "monthly")


def test_daily_amount_above_daily_limit_is_monthly():
    ad = parse_ad("Сдам 1-к, 20 000 в сутки")
    assert (ad.price_rub, ad.price_daily_rub) == (20000, None)


def test_offer_phrasing_is_not_demand():
    ad = parse_ad("Сдам 1-к 38 м², 30 000 в месяц. Снять можно с 1 декабря.")
    assert ad.is_demand is False


def test_negated_sale_is_not_sale():
    ad = parse_ad("Квартира не продается, сдам 1-к 30 000 в месяц")
    assert ad.is_sale is False


def test_negated_daily_is_not_daily():
    ad = parse_ad("Посуточно не сдаю, сдам 1-к 30000 в месяц")
    assert (ad.is_daily, ad.price_kind) == (False, "monthly")


def test_confidence():
    assert parse_ad("Сдам 1-к 38 м², 30 000 в месяц").parse_confidence == "high"
    assert parse_ad("Сдам 1-к, 30 000 в месяц").parse_confidence == "medium"
    assert parse_ad("Сдам квартиру, звоните").parse_confidence == "low"
