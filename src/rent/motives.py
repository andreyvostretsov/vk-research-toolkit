"""Мотивы из текста объявления: разметка, полярность, флаг формата."""

from __future__ import annotations

FREE = "free"
TEMPLATE = "template"

# Поля анкеты, которой портал публикует объявление: цена, адрес, площадь.
FORM_MARKERS: tuple[str, ...] = ("район:", "цена:", "адрес:", "площадь:", "☎", "whatsapp")
# Каркас сайта-посредника: встречается в каждой его публикации, даже если полей всего два.
SITE_SCAFFOLD: tuple[str, ...] = ("сдам без посредников", "bezposrednikov")


def normalize(text: object) -> str:
    """Нижний регистр, `ё` → `е`, одиночные пробелы."""
    value = str(text or "").lower().replace("ё", "е")
    return " ".join(value.split())


def text_kind(text: object) -> str:
    """`TEMPLATE`, если текст собран каркасом сайта или анкетой из трёх и более полей."""
    value = normalize(text)
    if any(marker in value for marker in SITE_SCAFFOLD):
        return TEMPLATE
    if sum(marker in value for marker in FORM_MARKERS) >= 3:
        return TEMPLATE
    return FREE
