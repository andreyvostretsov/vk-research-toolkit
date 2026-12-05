"""Мотивы из текста объявления: разметка, полярность, флаг формата."""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

FREE = "free"
TEMPLATE = "template"

OFFER = "offer"
RESTRICTION = "restriction"

# Поля анкеты, которой портал публикует объявление: цена, адрес, площадь.
FORM_MARKERS: tuple[str, ...] = ("район:", "цена:", "адрес:", "площадь:", "☎", "whatsapp")
# Каркас сайта-посредника: встречается в каждой его публикации, даже если полей всего два.
SITE_SCAFFOLD: tuple[str, ...] = ("сдам без посредников", "bezposrednikov")

# Двенадцать кодов и фрагменты, которых достаточно, чтобы считать мотив названным.
# Слова без окончаний ловятся по основе, короткие — с границей слова, чтобы «парк»
# не срабатывал на «парковке», а «лес» — на «лестнице».
MOTIVES: dict[str, tuple[str, ...]] = {
    "school": (r"школ", r"садик", r"детский сад", r"гимнази", r"лицей"),
    "park": (r"парк(?:а|и|е|у|ом)?\b", r"сквер", r"набережн", r"лес(?:а|у|е|ом)?\b", r"рощ", r"озер(?:о|а|е|ом)?\b"),
    "transport": (r"остановк", r"автобус", r"трамва", r"троллейбус", r"метро", r"транспорт", r"до центра"),
    "parking": (r"парковк", r"паркинг", r"машиномест", r"гараж", r"стоянк"),
    "pets": (r"животн", r"кошк", r"собак", r"питомц"),
    "furniture": (r"мебел", r"диван", r"шкаф", r"кроват", r"стиральн", r"холодильник", r"посудомоеч"),
    "renovation": (r"ремонт", r"новострой", r"новый дом", r"никто не жил", r"свеж\w*\s+ремонт"),
    "infrastructure": (r"магазин", r"\bтц\b", r"аптек", r"поликлиник", r"больниц", r"фитнес", r"спортзал"),
    "quiet_yard": (r"тихий двор", r"закрытый двор", r"уютный двор", r"большой двор"),
    "balcony": (r"балкон", r"лоджи"),
    "work_study": (r"рядом работ", r"близко к работ", r"университет", r"\bсфу\b", r"сибгу", r"институт", r"техникум"),
    "no_deposit": (r"без залог", r"без комисси", r"без депозит"),
}

MOTIVE_CODES: tuple[str, ...] = tuple(MOTIVES)

# Отрицание перед мотивом переворачивает полярность: мотив назван, но как ограничение.
# Слова сравниваются целиком: «недалеко от школы» — это удобство, а не запрет.
NEGATIONS: tuple[str, ...] = ("без", "не", "нет", "нельзя")
NEGATION_STEMS: tuple[str, ...] = ("запрещ", "требу")

_PATTERNS: dict[str, re.Pattern[str]] = {
    code: re.compile("|".join(patterns)) for code, patterns in MOTIVES.items()
}
_TOKEN_RE = re.compile(r"[а-яёa-z]+")
_WINDOW = 3


@dataclass(frozen=True)
class MotiveHit:
    """Одно упоминание мотива: код, полярность и место в тексте."""

    code: str
    polarity: str
    start: int
    end: int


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


def _polarity(value: str, start: int, code: str) -> str:
    """Полярность мотива по словам слева от совпадения."""
    if code == "no_deposit":
        return OFFER
    tokens = _TOKEN_RE.findall(value[:start])[-_WINDOW:]
    for token in tokens:
        if token in NEGATIONS or token.startswith(NEGATION_STEMS):
            return RESTRICTION
    return OFFER


def extract_motives(text: object) -> list[MotiveHit]:
    """Хиты мотивов в тексте: по одному на пару «код — полярность», в порядке появления."""
    value = normalize(text)
    if not value:
        return []
    found: dict[tuple[str, str], MotiveHit] = {}
    for code, pattern in _PATTERNS.items():
        for match in pattern.finditer(value):
            hit = MotiveHit(code, _polarity(value, match.start(), code), match.start(), match.end())
            found.setdefault((code, hit.polarity), hit)
    return sorted(found.values(), key=lambda hit: (hit.start, hit.code, hit.polarity))


def add_motives_column(frame: pd.DataFrame, text_column: str = "text") -> pd.DataFrame:
    """Копия таблицы с колонкой `motives` — списком хитов на каждое объявление."""
    result = frame.copy()
    if text_column not in result.columns:
        result["motives"] = [[] for _ in range(len(result))]
        return result
    result["motives"] = [extract_motives(text) for text in result[text_column]]
    return result
