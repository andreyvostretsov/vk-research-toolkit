"""Флаг формата текста: шаблонные публикации против свободных объявлений."""

from src.rent.motives import FREE, TEMPLATE, text_kind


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
