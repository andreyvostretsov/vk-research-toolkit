"""Таблица объявлений: нормализация текста, дедупликация и основная выборка."""

from __future__ import annotations

import re
from typing import Any, Iterable, Sequence

import pandas as pd

from .config import RentConfig
from .extract import PARSE_VERSION, parse_ad
from .geo import GeoResolver

ADS_COLUMNS: tuple[str, ...] = (
    "post_id",
    "group_id",
    "group_screen",
    "date",
    "month",
    "url",
    "text",
    "price_rub",
    "price_raw",
    "price_kind",
    "price_inferred",
    "price_daily_rub",
    "area_m2",
    "rooms",
    "segment",
    "district",
    "microdistrict",
    "in_city",
    "street",
    "is_daily",
    "utilities_included",
    "deposit",
    "owner_claim",
    "agent_claim",
    "is_commercial",
    "is_sale",
    "is_demand",
    "duplicate_of",
    "parse_confidence",
    "parse_version",
)

TEXT_LIMIT = 2000
SHINGLE_SIZE = 4

URL_RE = re.compile(r"https?://\S+|www\.\S+")
PHONE_RE = re.compile(
    r"(?:\+7|[78])[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}"
)
CONTACT_RE = re.compile(
    r"тел\.?|телефон\w*|whatsapp\w*|ватсап\w*|viber|вайбер\w*|telegram\w*"
    r"|телеграм\w*|инстаграм\w*|instagram\w*|t\.me|звоните|звонить"
)
EMOJI_RE = re.compile(
    "[" "\U0001F000-\U0001FAFF" "\u2600-\u27BF" "\u2B00-\u2BFF" "\uFE0F" "\u2190-\u21FF" "]"
)
PUNCT_RE = re.compile(r"[^\w\s-]+", re.UNICODE)
LONE_HYPHEN_RE = re.compile(r"(?<!\w)-|-(?!\w)")
UNDERSCORE_RE = re.compile(r"_+")


def normalize_text(text: str) -> str:
    """Ключ для дедупликации: нижний регистр, без контактов, ссылок и пунктуации."""
    low = " ".join(str(text or "").split()).lower().replace("ё", "е")
    low = low.replace("\u00a0", " ").replace("\u2009", " ")
    low = URL_RE.sub(" ", low)
    low = PHONE_RE.sub(" ", low)
    low = CONTACT_RE.sub(" ", low)
    low = EMOJI_RE.sub(" ", low)
    low = PUNCT_RE.sub(" ", low)
    low = LONE_HYPHEN_RE.sub(" ", low)
    low = UNDERSCORE_RE.sub(" ", low)
    return " ".join(low.split())


def _shingles(text: str) -> frozenset[tuple[str, ...]]:
    words = text.split()
    if not words:
        return frozenset()
    if len(words) < SHINGLE_SIZE:
        return frozenset({tuple(words)})
    return frozenset(
        tuple(words[index : index + SHINGLE_SIZE])
        for index in range(len(words) - SHINGLE_SIZE + 1)
    )


def _jaccard(left: frozenset, right: frozenset) -> float:
    if not left or not right:
        return 0.0
    union = len(left | right)
    return len(left & right) / union if union else 0.0


def _dates(column: pd.Series) -> list[pd.Timestamp]:
    parsed = pd.to_datetime(column, errors="coerce", utc=True)
    return list(parsed)


def _day_gap(left: pd.Timestamp, right: pd.Timestamp) -> float:
    if pd.isna(left) or pd.isna(right):
        return float("inf")
    return abs((left - right).days)


def mark_duplicates(
    df: pd.DataFrame,
    *,
    exact_days: int = 30,
    near_days: int = 14,
    jaccard: float = 0.85,
) -> pd.DataFrame:
    """Пометить дубли: точные (текст + цена + метраж) и близкие (шинглы)."""
    result = df.copy()
    if "duplicate_of" not in result.columns:
        result["duplicate_of"] = None
    result["duplicate_of"] = [
        None if pd.isna(value) else value for value in result["duplicate_of"]
    ]
    if result.empty:
        return result

    dates = _dates(result["date"]) if "date" in result.columns else [pd.NaT] * len(result)
    norm = [normalize_text(text) for text in result.get("text", pd.Series([""] * len(result)))]
    prices = list(result["price_rub"]) if "price_rub" in result.columns else [None] * len(result)
    areas = list(result["area_m2"]) if "area_m2" in result.columns else [None] * len(result)
    # NaN после read_csv не равен сам себе, поэтому в ключ дедупликации идёт None.
    prices = [None if pd.isna(value) else value for value in prices]
    areas = [None if pd.isna(value) else value for value in areas]
    post_ids = list(result["post_id"]) if "post_id" in result.columns else list(range(len(result)))

    count = len(result)
    order = sorted(
        range(count),
        key=lambda i: (pd.isna(dates[i]), dates[i] if not pd.isna(dates[i]) else None),
    )

    duplicates: list[Any] = [None] * count

    # Точный дубль: одинаковый текст, цена и метраж в пределах окна.
    latest_original: dict[tuple, int] = {}
    for position in order:
        key = (norm[position], prices[position], areas[position])
        origin = latest_original.get(key)
        if origin is not None and _day_gap(dates[position], dates[origin]) <= exact_days:
            duplicates[position] = post_ids[origin]
            continue
        latest_original[key] = position

    # Близкий дубль: шинглы по 4 слова, Жаккар ≥ порога, только без метки и при той же цене.
    # Индекс строится по крайним шинглам: у почти одинаковых текстов они совпадают с
    # вероятностью не ниже Жаккара, а перебор всех общих шинглов на 200 тысячах
    # объявлений был бы квадратичным.
    shingles = [_shingles(text) for text in norm]
    index: dict[tuple[str, ...], list[int]] = {}
    for position in order:
        if duplicates[position] is not None or not shingles[position]:
            continue
        own = shingles[position]
        keys = {min(own), max(own)}
        for candidate in {item for key in keys for item in index.get(key, ())}:
            if candidate == position or duplicates[candidate] is not None:
                continue
            if _day_gap(dates[position], dates[candidate]) > near_days:
                continue
            if (
                prices[position] is not None
                and prices[candidate] is not None
                and prices[position] != prices[candidate]
            ):
                continue
            if _jaccard(own, shingles[candidate]) >= jaccard:
                duplicates[position] = post_ids[candidate]
                break
        for key in keys:
            index.setdefault(key, []).append(position)

    result["duplicate_of"] = duplicates
    return result


def _timestamp(value: Any) -> pd.Timestamp | None:
    if value is None or value == "":
        return None
    moment = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(moment) else moment


def build_ads(
    posts: Iterable[dict],
    resolver: GeoResolver,
    config: RentConfig | None = None,
    *,
    stats: dict[str, int] | None = None,
) -> pd.DataFrame:
    """Строки JSONL → таблица объявлений жилой аренды.

    `stats` заполняется счётчиками отброшенных постов, чтобы потери были видны
    в `quality.json`, а не исчезали молча.
    """
    monthly_min = config.monthly_price_min if config else 3000
    monthly_max = config.monthly_price_max if config else 500000
    area_min = config.area_min if config else 8.0
    area_max = config.area_max if config else 300.0

    rows: list[dict[str, Any]] = []
    counters = stats if stats is not None else {}
    counters.setdefault("kept", 0)
    counters.setdefault("geo_conflicts", 0)
    for key in ("dropped_is_commercial", "dropped_is_sale", "dropped_is_demand"):
        counters.setdefault(key, 0)
    for post in posts:
        text = " ".join(str(post.get("text") or "").split())[:TEXT_LIMIT]
        parsed = parse_ad(
            text,
            monthly_min=monthly_min,
            monthly_max=monthly_max,
            area_min=area_min,
            area_max=area_max,
        )
        if parsed.is_commercial or parsed.is_sale or parsed.is_demand:
            if parsed.is_commercial:
                counters["dropped_is_commercial"] += 1
            if parsed.is_sale:
                counters["dropped_is_sale"] += 1
            if parsed.is_demand:
                counters["dropped_is_demand"] += 1
            continue
        counters["kept"] += 1
        place = resolver.resolve(text)
        if place.microdistrict and place.district:
            parent = resolver.microdistricts.get(
                " ".join(place.microdistrict.split()).lower().replace("ё", "е")
            )
            if parent and parent != place.district:
                counters["geo_conflicts"] = counters.get("geo_conflicts", 0) + 1
        date = _timestamp(post.get("date"))
        rows.append(
            {
                "post_id": post.get("post_id"),
                "group_id": post.get("group_id"),
                "group_screen": post.get("group_screen"),
                "date": date,
                "month": date.strftime("%Y-%m") if date is not None else None,
                "url": post.get("url"),
                "text": text,
                "price_rub": parsed.price_rub,
                "price_raw": parsed.price_raw,
                "price_kind": parsed.price_kind,
                "price_inferred": parsed.price_inferred,
                "price_daily_rub": parsed.price_daily_rub,
                "area_m2": parsed.area_m2,
                "rooms": parsed.rooms,
                "segment": parsed.segment,
                "district": place.district,
                "microdistrict": place.microdistrict,
                "in_city": place.in_city,
                "street": place.street,
                "is_daily": parsed.is_daily,
                "utilities_included": parsed.utilities_included,
                "deposit": parsed.deposit,
                "owner_claim": parsed.owner_claim,
                "agent_claim": parsed.agent_claim,
                "is_commercial": parsed.is_commercial,
                "is_sale": parsed.is_sale,
                "is_demand": parsed.is_demand,
                "duplicate_of": None,
                "parse_confidence": parsed.parse_confidence,
                "parse_version": PARSE_VERSION,
            }
        )

    frame = pd.DataFrame(rows, columns=list(ADS_COLUMNS))
    return mark_duplicates(frame)


def clean_ads(ads: pd.DataFrame) -> pd.DataFrame:
    """Основная выборка для медиан: квартиры, длительный срок, Красноярск, без дублей."""
    if ads.empty:
        return ads.copy()

    def column(name: str, fallback: Any) -> pd.Series:
        if name in ads.columns:
            return ads[name]
        return pd.Series([fallback] * len(ads), index=ads.index)

    duplicates = column("duplicate_of", None)
    mask = (
        duplicates.isna()
        & (column("price_kind", "unknown") == "monthly")
        & column("price_rub", None).notna()
        & (column("segment", "unknown") == "apartment")
        & (column("in_city", None) != False)  # noqa: E712 — False и None ведут себя по-разному
    )
    return ads[mask].reset_index(drop=True)
