"""Таблицы цен: месячная динамика, районы, комнатность, сезонность, состав, индекс."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
import pandas as pd

from .clean import clean_ads

MIN_ADS_PER_MONTH = 30
MIN_DISTRICT_ADS = 20

MONTHLY_COLUMNS = [
    "month",
    "n",
    "median",
    "mean",
    "p25",
    "p75",
    "median_per_m2",
    "median_ex_inferred",
    "below_threshold",
]
DISTRICT_COLUMNS = ["district", "period", "n", "median", "median_per_m2"]
ROOMS_COLUMNS = ["rooms", "month", "n", "median"]
SEASONALITY_COLUMNS = ["month_of_year", "median_deviation", "n_years"]
COMPOSITION_COLUMNS = [
    "month",
    "n",
    "share_studio",
    "share_room",
    "share_daily",
    "share_utilities",
    "share_owner",
    "share_agent",
]
INDEX_COLUMNS = ["month", "n", "median"]


def _column(frame: pd.DataFrame, name: str, fallback: Any = None) -> pd.Series:
    if name in frame.columns:
        return frame[name]
    return pd.Series([fallback] * len(frame), index=frame.index)


def _with_month(ads: pd.DataFrame) -> pd.DataFrame:
    frame = ads.copy()
    derived = pd.to_datetime(_column(frame, "date"), errors="coerce").dt.strftime("%Y-%m")
    if "month" not in frame.columns:
        frame["month"] = derived
        return frame
    frame["month"] = frame["month"].astype(object)
    missing = frame["month"].isna() | (frame["month"] == "")
    if missing.any():
        frame.loc[missing, "month"] = derived[missing]
    return frame


def _median(values: pd.Series) -> float | None:
    values = pd.to_numeric(values, errors="coerce").dropna()
    return float(values.median()) if len(values) else None


def _price_per_m2(frame: pd.DataFrame) -> pd.Series:
    prices = pd.to_numeric(_column(frame, "price_rub"), errors="coerce")
    area = pd.to_numeric(_column(frame, "area_m2"), errors="coerce")
    ratio = prices / area.replace(0, np.nan)
    return ratio.replace([np.inf, -np.inf], np.nan)


def _month_stats(part: pd.DataFrame) -> dict[str, Any]:
    prices = pd.to_numeric(_column(part, "price_rub"), errors="coerce")
    valid = prices.dropna()
    inferred = _column(part, "price_inferred", False).fillna(False).astype(bool)
    return {
        "n": int(len(part)),
        "median": float(valid.median()) if len(valid) else None,
        "mean": float(valid.mean()) if len(valid) else None,
        "p25": float(valid.quantile(0.25)) if len(valid) else None,
        "p75": float(valid.quantile(0.75)) if len(valid) else None,
        "median_per_m2": _median(_price_per_m2(part)),
        "median_ex_inferred": _median(prices[~inferred]),
    }


def monthly_table(ads: pd.DataFrame, *, min_n: int = MIN_ADS_PER_MONTH) -> pd.DataFrame:
    """Медиана, среднее, квартили и цена за м² по месяцам."""
    frame = _with_month(ads)
    if frame.empty:
        return pd.DataFrame(columns=MONTHLY_COLUMNS)
    rows = []
    for month, part in frame.groupby("month", sort=True):
        stats = _month_stats(part)
        rows.append({"month": month, **stats, "below_threshold": stats["n"] < min_n})
    return pd.DataFrame(rows, columns=MONTHLY_COLUMNS)


def district_table(
    ads: pd.DataFrame, *, period: str = "month", min_n: int = MIN_DISTRICT_ADS
) -> pd.DataFrame:
    """Район × месяц (или год). Районы с малым числом объявлений скрываются."""
    frame = _with_month(ads)
    if frame.empty:
        return pd.DataFrame(columns=DISTRICT_COLUMNS)
    frame = frame[frame["district"].notna()] if "district" in frame.columns else frame.iloc[0:0]
    if frame.empty:
        return pd.DataFrame(columns=DISTRICT_COLUMNS)
    if period == "year":
        frame = frame.assign(period=frame["month"].astype(str).str.slice(0, 4))
    else:
        frame = frame.assign(period=frame["month"].astype(str))
    rows = []
    for (district, label), part in frame.groupby(["district", "period"], sort=True):
        prices = pd.to_numeric(_column(part, "price_rub"), errors="coerce").dropna()
        if len(part) < min_n or not len(prices):
            continue
        rows.append(
            {
                "district": district,
                "period": label,
                "n": int(len(part)),
                "median": float(prices.median()),
                "median_per_m2": _median(_price_per_m2(part)),
            }
        )
    return pd.DataFrame(rows, columns=DISTRICT_COLUMNS)


def rooms_table(ads: pd.DataFrame) -> pd.DataFrame:
    """Комнатность × месяц, только квартиры."""
    frame = _with_month(ads)
    if frame.empty:
        return pd.DataFrame(columns=ROOMS_COLUMNS)
    frame = frame[_column(frame, "segment", "unknown") == "apartment"]
    frame = frame[frame["rooms"].notna()]
    rows = []
    for (rooms, month), part in frame.groupby(["rooms", "month"], sort=True):
        prices = pd.to_numeric(_column(part, "price_rub"), errors="coerce").dropna()
        if not len(prices):
            continue
        rows.append(
            {
                "rooms": int(rooms),
                "month": month,
                "n": int(len(part)),
                "median": float(prices.median()),
            }
        )
    return pd.DataFrame(rows, columns=ROOMS_COLUMNS)


def seasonality_table(ads: pd.DataFrame) -> pd.DataFrame:
    """Сезонное отклонение месяца от центрированной 12-месячной средней.

    Средняя убирает и общий уровень, и тренд, поэтому в отклонении остаётся только
    внутригодовой рисунок. Прежний способ (медиана месяца к медиане года) смешивал
    сезонность с ростом цен внутри года.
    """
    frame = _with_month(ads)
    if frame.empty:
        return pd.DataFrame(columns=SEASONALITY_COLUMNS)
    frame = frame.copy()
    frame["price_rub"] = pd.to_numeric(_column(frame, "price_rub"), errors="coerce")
    frame = frame.dropna(subset=["price_rub", "month"])
    if frame.empty:
        return pd.DataFrame(columns=SEASONALITY_COLUMNS)
    series = frame.groupby("month")["price_rub"].median().sort_index()
    if len(series) < 13:
        return pd.DataFrame(columns=SEASONALITY_COLUMNS)
    trend = series.rolling(12, center=True, min_periods=12).mean()
    ratio = (series / trend).replace([np.inf, -np.inf], np.nan).dropna()
    if ratio.empty:
        return pd.DataFrame(columns=SEASONALITY_COLUMNS)
    labels = ratio.index.astype(str)
    table = pd.DataFrame(
        {
            "month_of_year": pd.to_numeric(labels.str.slice(5, 7), errors="coerce"),
            "year": labels.str.slice(0, 4),
            "ratio": ratio.to_numpy(),
        }
    ).dropna(subset=["month_of_year"])
    rows = []
    for month_number, part in table.groupby("month_of_year", sort=True):
        rows.append(
            {
                "month_of_year": int(month_number),
                "median_deviation": float(part["ratio"].median()) - 1,
                "n_years": int(part["year"].nunique()),
            }
        )
    return pd.DataFrame(rows, columns=SEASONALITY_COLUMNS)


def _share(frame: pd.DataFrame, mask: pd.Series) -> float | None:
    if frame.empty:
        return None
    return float(mask.fillna(False).astype(bool).mean())


def composition_table(ads: pd.DataFrame) -> pd.DataFrame:
    """Доли студий, комнат, посуточных, «всё включено», собственников и агентств.

    Знаменатель — объявления с ценой или периодом (spec §10.7), без дублей.
    """
    frame = _with_month(ads)
    if frame.empty:
        return pd.DataFrame(columns=COMPOSITION_COLUMNS)
    duplicates = _column(frame, "duplicate_of", None)
    has_price = pd.to_numeric(_column(frame, "price_rub"), errors="coerce").notna() | pd.to_numeric(
        _column(frame, "price_daily_rub"), errors="coerce"
    ).notna()
    has_period = _column(frame, "price_kind", "unknown") != "unknown"
    frame = frame[duplicates.isna() & (has_price | has_period)]
    if frame.empty:
        return pd.DataFrame(columns=COMPOSITION_COLUMNS)
    rows = []
    for month, part in frame.groupby("month", sort=True):
        rooms = pd.to_numeric(_column(part, "rooms"), errors="coerce")
        rows.append(
            {
                "month": month,
                "n": int(len(part)),
                "share_studio": _share(part, rooms == 0),
                "share_room": _share(part, _column(part, "segment", "unknown") == "room"),
                "share_daily": _share(part, _column(part, "is_daily", False)),
                "share_utilities": _share(part, _column(part, "utilities_included", False)),
                "share_owner": _share(part, _column(part, "owner_claim", False)),
                "share_agent": _share(part, _column(part, "agent_claim", False)),
            }
        )
    return pd.DataFrame(rows, columns=COMPOSITION_COLUMNS)


def index_table(ads: pd.DataFrame) -> pd.DataFrame:
    """Фиксированная корзина: 1-комнатная, 35–45 м², длительный срок, без дублей."""
    frame = _with_month(ads)
    if frame.empty:
        return pd.DataFrame(columns=INDEX_COLUMNS)
    rooms = pd.to_numeric(_column(frame, "rooms"), errors="coerce")
    area = pd.to_numeric(_column(frame, "area_m2"), errors="coerce")
    basket = (
        (rooms == 1)
        & (area >= 35)
        & (area <= 45)
        & (_column(frame, "price_kind", "unknown") == "monthly")
        & _column(frame, "duplicate_of", None).isna()
    )
    frame = frame[basket]
    if frame.empty:
        return pd.DataFrame(columns=INDEX_COLUMNS)
    rows = []
    for month, part in frame.groupby("month", sort=True):
        prices = pd.to_numeric(_column(part, "price_rub"), errors="coerce").dropna()
        if not len(prices):
            continue
        rows.append({"month": month, "n": int(len(part)), "median": float(prices.median())})
    return pd.DataFrame(rows, columns=INDEX_COLUMNS)


def _share_of(frame: pd.DataFrame, mask: pd.Series) -> float | None:
    if frame.empty:
        return None
    return float(mask.fillna(False).astype(bool).mean())


def quality_report(
    ads: pd.DataFrame,
    posts_total: int,
    unknown_streets: Sequence[str] = (),
    geo_conflicts: int = 0,
) -> dict[str, Any]:
    """Знаменатели и метрики покрытия: от всех постов, а не от очищенных."""
    frame = _with_month(ads)
    duplicates = _column(frame, "duplicate_of", None)
    prices = pd.to_numeric(_column(frame, "price_rub"), errors="coerce")
    inferred = _column(frame, "price_inferred", False).fillna(False).astype(bool)

    district = _column(frame, "district", None)
    street = _column(frame, "street", None)
    in_city = _column(frame, "in_city", None)
    addressed = district.notna() | street.notna()
    coverage = float((district.notna() & addressed).sum() / addressed.sum()) if addressed.any() else None

    by_group: dict[str, dict[str, float | None]] = {}
    if "group_screen" in frame.columns:
        for group, part in frame.groupby("group_screen", sort=True):
            group_prices = pd.to_numeric(_column(part, "price_rub"), errors="coerce")
            group_area = pd.to_numeric(_column(part, "area_m2"), errors="coerce")
            by_group[str(group)] = {
                "ads": int(len(part)),
                "price_share": _share_of(part, group_prices.notna()),
                "area_share": _share_of(part, group_area.notna()),
                "both_share": _share_of(part, group_prices.notna() & group_area.notna()),
            }

    by_year: dict[str, dict[str, float | None]] = {}
    if not frame.empty:
        years = frame["month"].astype(str).str.slice(0, 4)
        for year, part in frame.groupby(years, sort=True):
            year_prices = pd.to_numeric(_column(part, "price_rub"), errors="coerce")
            year_area = pd.to_numeric(_column(part, "area_m2"), errors="coerce")
            by_year[str(year)] = {
                "ads": int(len(part)),
                "price_share": _share_of(part, year_prices.notna()),
                "area_share": _share_of(part, year_area.notna()),
                "both_share": _share_of(part, year_prices.notna() & year_area.notna()),
            }

    # Месяцы считаем по основной выборке, иначе порог расходится с rent_monthly.csv.
    monthly = monthly_table(clean_ads(frame))
    return {
        "posts_total": int(posts_total),
        "ads_total": int(len(frame)),
        "ads_clean": int(len(clean_ads(frame))),
        "duplicate_share": _share_of(frame, duplicates.notna()),
        "price_share": _share_of(frame, prices.notna()),
        "price_inferred_share": _share_of(frame, inferred & prices.notna()),
        "district_coverage": coverage,
        "in_city_null_share": _share_of(frame, in_city.isna()),
        "parse_coverage_by_group": by_group,
        "parse_coverage_by_year": by_year,
        "geo_conflicts": int(geo_conflicts),
        "ads_per_month": {str(row["month"]): int(row["n"]) for _, row in monthly.iterrows()},
        "months_below_threshold": [str(m) for m in monthly.loc[monthly["below_threshold"], "month"]]
        if not monthly.empty
        else [],
        "unknown_streets": list(unknown_streets)[:200],
        "audit_errors": {},
    }
