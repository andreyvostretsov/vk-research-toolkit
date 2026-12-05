"""Мотивы из текста объявления: разметка, полярность, флаг формата."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Sequence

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

# Подписи для таблиц и рисунков: код в данных, русское имя на экране.
MOTIVE_TITLES: dict[str, str] = {
    "school": "школы и садики",
    "park": "парк и лес",
    "transport": "остановка и транспорт",
    "parking": "парковка",
    "pets": "животные",
    "furniture": "мебель и техника",
    "renovation": "ремонт и новизна",
    "infrastructure": "магазины и услуги",
    "quiet_yard": "тихий двор",
    "balcony": "балкон",
    "work_study": "работа и учёба",
    "no_deposit": "без залога",
}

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
    """Нижний регистр, `ё` → `е`, одиночные пробелы; пропуск читается как пустая строка."""
    if text is None or text is pd.NA or (not isinstance(text, str) and pd.isna(text)):
        value = ""
    else:
        value = str(text)
    return " ".join(value.lower().replace("ё", "е").split())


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


MOTIVE_COLUMNS = ["code", "n_ads", "n_hits", "share", "lo", "hi", "thin"]


def wilson_interval(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Интервал доли по Уилсону: при малых n не схлопывается в точку."""
    if total <= 0:
        return (0.0, 0.0)
    p = hits / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def _keys(by: str | Sequence[str]) -> list[str]:
    return [by] if isinstance(by, str) else list(by)


def motive_shares(
    frame: pd.DataFrame,
    by: str | Sequence[str] = "district",
    polarity: str = OFFER,
    kind: str | None = FREE,
    min_n: int = 300,
) -> pd.DataFrame:
    """Доля объявлений с мотивом по группам: знаменатель — все объявления среза."""
    keys = _keys(by)
    columns = keys + MOTIVE_COLUMNS
    empty = pd.DataFrame(columns=columns)
    if frame.empty or "text" not in frame.columns:
        return empty
    work = frame
    if kind is not None:
        work = work[[text_kind(text) == kind for text in work["text"]]]
    if work.empty:
        return empty
    # Объявление без района не образует район: в таблицу по районам оно не попадает,
    # а его доля видна в motives_quality.json.
    work = work.dropna(subset=keys)
    if work.empty:
        return empty
    hits = [extract_motives(text) for text in work["text"]]
    rows: list[dict[str, object]] = []
    for key, positions in work.groupby(keys, sort=True, dropna=False).indices.items():
        values = key if isinstance(key, tuple) else (key,)
        label = dict(zip(keys, values))
        group = [hits[position] for position in positions]
        n_ads = len(group)
        for code in MOTIVE_CODES:
            n_hits = sum(any(hit.code == code and hit.polarity == polarity for hit in item) for item in group)
            share = n_hits / n_ads
            lo, hi = wilson_interval(n_hits, n_ads)
            rows.append(
                {
                    **label,
                    "code": code,
                    "n_ads": n_ads,
                    "n_hits": n_hits,
                    "share": share,
                    "lo": lo,
                    "hi": hi,
                    "thin": n_ads < min_n,
                }
            )
    result = pd.DataFrame(rows, columns=columns)
    return result.sort_values(keys + ["code"]).reset_index(drop=True)


def motive_matrix(shares: pd.DataFrame, by: str = "district") -> pd.DataFrame:
    """Широкая таблица «группа × код»: доли мотивов, пропуски заполнены нулём."""
    if shares.empty:
        return pd.DataFrame()
    index = by
    return shares.pivot(index=index, columns="code", values="share").fillna(0.0)


def motive_index(shares: pd.DataFrame, by: str = "district") -> pd.DataFrame:
    """Доля мотива в группе, делённая на долю того же мотива по всему срезу."""
    keys = _keys(by)
    columns = keys + ["code", "share", "index"]
    if shares.empty:
        return pd.DataFrame(columns=columns)
    totals = shares.groupby("code")[["n_hits", "n_ads"]].sum()
    city = (totals["n_hits"] / totals["n_ads"]).where(totals["n_ads"] > 0)
    result = shares.copy()
    result["index"] = result["share"] / result["code"].map(city)
    return result[columns].reset_index(drop=True)
