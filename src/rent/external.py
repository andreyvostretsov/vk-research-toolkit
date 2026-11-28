"""Внешние ряды, которыми проверяются объяснения динамики аренды.

Ряды лежат рядом с остальными артефактами проекта: `key_rate.csv` — ключевая
ставка Банка России, `mortgage_rate_krsk.csv` — средневзвешенная ставка по
ипотеке в Красноярском крае, `cpi_krsk.csv` — месячная инфляция в крае,
`housing_krsk.csv` — годовой ввод жилья. Всё собирает
`scripts/fetch_rent_external.py`; здесь только разбор, чтение и сведение.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import ConfigError

KEY_RATE = "key_rate.csv"
MORTGAGE_RATE = "mortgage_rate_krsk.csv"
CPI = "cpi_krsk.csv"
HOUSING = "housing_krsk.csv"
SOURCES = "SOURCES.md"

KRAI = "Красноярский край"
DAILY_ROW_RE = re.compile(
    r"<td[^>]*>\s*(\d{2}\.\d{2}\.\d{4})\s*</td>\s*<td[^>]*>\s*([\d]+(?:,\d+)?)\s*</td>"
)
SHEET_MONTH_RE = re.compile(r"^(\d{2})\((\d{4})\)$")


@dataclass(frozen=True)
class ExternalData:
    """Месячные ряды и годовой ввод жилья."""

    monthly: pd.DataFrame
    housing: pd.DataFrame


def _as_float(value: object) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip().replace(" ", "").replace("\u00a0", "").replace(",", ".")
    return float(text)


def parse_key_rate_html(html: str) -> list[tuple[str, float]]:
    """Достать из страницы ЦБ пары «дата, ставка»."""
    rows = DAILY_ROW_RE.findall(html)
    if not rows:
        raise ConfigError("В таблице ключевой ставки не нашлось ни одной строки")
    return [(date, _as_float(value)) for date, value in rows]


def monthly_from_daily(rows: list[tuple[str, float]]) -> pd.DataFrame:
    """Средняя ставка за месяц: ставка действует до следующего решения."""
    frame = pd.DataFrame(rows, columns=["date", "rate_pct"])
    frame["date"] = pd.to_datetime(frame["date"], format="%d.%m.%Y", errors="coerce")
    frame = frame.dropna(subset=["date"]).drop_duplicates("date", keep="last")
    if frame.empty:
        raise ConfigError("Ключевая ставка: не разобралась ни одна дата")
    frame = frame.sort_values("date")
    daily = (
        frame.set_index("date")["rate_pct"]
        .reindex(pd.date_range(frame["date"].min(), frame["date"].max(), freq="D"))
        .ffill()
    )
    monthly = daily.groupby(daily.index.to_period("M")).mean()
    return pd.DataFrame({"month": monthly.index.astype(str), "rate_pct": monthly.to_numpy()})


def _month_header_row(frame: pd.DataFrame) -> int:
    for index in range(min(10, len(frame))):
        if frame.iloc[index].astype(str).str.contains("Январь", na=False).any():
            return index
    raise ConfigError("Не нашлась строка заголовка с месяцами")


def parse_cbr_monthly(frame: pd.DataFrame, label: str = KRAI, start: str = "2019-01") -> pd.DataFrame:
    """Строка региона из таблиц ЦБ: заголовок — «Январь 2019», дальше месяцы подряд."""
    _month_header_row(frame)
    names = frame[0].astype(str).str.strip()
    matches = frame.index[names == label]
    if not len(matches):
        raise ConfigError(f"В таблице ЦБ нет строки «{label}»")
    width = frame.shape[1] - 1
    months = pd.period_range(start, periods=width, freq="M").astype(str)
    values = [_as_float(value) for value in frame.iloc[matches[0], 1:].tolist()]
    return pd.DataFrame({"month": months, "value": values})


def _year_of(value: object) -> int | None:
    """Год из ячейки заголовка: числа и подписи вида «20251)»."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (int, float)):
        year = int(value)
        return year if 1990 <= year <= 2030 else None
    match = re.match(r"\s*(\d{4})", str(value))
    if not match:
        return None
    year = int(match.group(1))
    return year if 1990 <= year <= 2030 else None


def parse_housing_annual(frame: pd.DataFrame, label: str = KRAI) -> pd.DataFrame:
    """Годовая строка региона из файла Росстата «введено жилья, млн кв. м»."""
    years: list[int] = []
    for index in range(min(12, len(frame))):
        row_years = [_year_of(value) for value in frame.iloc[index, 1:].tolist()]
        if sum(year is not None for year in row_years) >= 5:
            years = [year for year in row_years if year is not None]
            break
    if not years:
        raise ConfigError("В файле Росстата не нашлась строка с годами")
    names = frame[0].astype(str).str.strip()
    matches = frame.index[names == label]
    if not len(matches):
        raise ConfigError(f"В таблице Росстата нет строки «{label}»")
    values = frame.iloc[matches[0], 1 : 1 + len(years)].tolist()
    return pd.DataFrame({"year": years, "mln_m2": [_as_float(value) for value in values]})


def parse_cpi_frames(frames: dict[str, pd.DataFrame], label: str = KRAI) -> pd.DataFrame:
    """Месячная инфляция региона из листов «01(2022)», «02(2022)», …"""
    rows: list[dict[str, object]] = []
    for sheet, frame in frames.items():
        match = SHEET_MONTH_RE.match(sheet.strip())
        if not match:
            continue
        month, year = match.group(1), match.group(2)
        names = frame.iloc[:, 1].astype(str).str.strip()
        hits = frame.index[names == label]
        if not len(hits):
            continue
        rows.append({"month": f"{year}-{month}", "pct_prev": _as_float(frame.iloc[hits[0], 2])})
    if not rows:
        raise ConfigError(f"В файле Росстата нет месячной инфляции по «{label}»")
    return pd.DataFrame(rows).sort_values("month").reset_index(drop=True)


def _read(directory: Path, name: str, columns: dict[str, str]) -> pd.DataFrame:
    path = directory / name
    if not path.is_file():
        raise ConfigError(
            f"Нет внешнего ряда: {path}. Соберите его: `python scripts/fetch_rent_external.py`."
        )
    frame = pd.read_csv(path)
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ConfigError(f"В {path} нет колонок: {', '.join(missing)}")
    return frame.rename(columns=columns)


def load_external(directory: Path | str) -> ExternalData:
    """Прочитать внешние ряды и свести месячные по колонке `month`."""
    base = Path(directory)
    key = _read(base, KEY_RATE, {"rate_pct": "key_rate_pct"})
    rate = _read(base, MORTGAGE_RATE, {"rate_pct": "mortgage_rate_pct"})
    cpi = _read(base, CPI, {"pct_prev": "cpi_pct_prev"})
    housing = _read(base, HOUSING, {"mln_m2": "housing_mln_m2"})

    monthly = key[["month", "key_rate_pct"]]
    for part in (rate[["month", "mortgage_rate_pct"]], cpi[["month", "cpi_pct_prev"]]):
        monthly = monthly.merge(part, on="month", how="outer")
    monthly = monthly.sort_values("month").reset_index(drop=True)
    housing = housing[["year", "housing_mln_m2"]].sort_values("year").reset_index(drop=True)
    return ExternalData(monthly=monthly, housing=housing)


def monthly_panel(rent_index: pd.DataFrame, external: pd.DataFrame) -> pd.DataFrame:
    """Свести индекс аренды с внешними рядами, добавить инфляцию и приросты.

    `cpi_index` — накопленная инфляция от первого известного месяца, этот месяц = 100;
    `rent_real_index` — аренда в ценах того же месяца.
    """
    if rent_index.empty:
        return pd.DataFrame(columns=["month", "rent_rub"])
    rent = rent_index[["month", "median"]].rename(columns={"median": "rent_rub"}).copy()
    panel = rent.merge(external, on="month", how="left").sort_values("month")
    if panel.empty:
        return pd.DataFrame(columns=["month", "rent_rub"])
    panel = panel.reset_index(drop=True)
    panel["rent_index"] = panel["rent_rub"] / panel["rent_rub"].iloc[0] * 100

    panel["cpi_index"] = float("nan")
    panel["rent_real_index"] = float("nan")
    if "cpi_pct_prev" in panel.columns:
        known = panel["cpi_pct_prev"].notna()
    else:
        known = pd.Series(False, index=panel.index)
    if known.any():
        # Первый известный месяц — база: аренда за него уже сложилась, поэтому его
        # собственная инфляция в сравнение не входит.
        index = (panel.loc[known, "cpi_pct_prev"] / 100).cumprod()
        index = index / index.iloc[0] * 100
        panel.loc[known, "cpi_index"] = index.to_numpy()
        base = panel.loc[known, "rent_rub"].iloc[0]
        panel["rent_real_index"] = (panel["rent_rub"] / base) / (panel["cpi_index"] / 100) * 100

    for column in ("rent_rub", "key_rate_pct", "mortgage_rate_pct", "cpi_index", "rent_real_index"):
        if column in panel.columns:
            panel[f"{column}_yoy"] = panel[column].pct_change(12) * 100
    return panel


def correlation_table(panel: pd.DataFrame) -> pd.DataFrame:
    """Корреляция аренды с каждым рядом: по уровням и по годовым приростам."""
    columns = [
        ("key_rate_pct", "ключевая ставка"),
        ("mortgage_rate_pct", "ставка по ипотеке"),
        ("cpi_index", "инфляция в крае"),
    ]
    rows = []
    for column, title in columns:
        if column not in panel.columns:
            continue
        level = panel[["rent_rub", column]].dropna()
        growth = panel[["rent_rub_yoy", f"{column}_yoy"]].dropna()
        rows.append(
            {
                "series": title,
                "corr_level": round(float(level["rent_rub"].corr(level[column])), 2)
                if len(level) > 2
                else float("nan"),
                "corr_yoy": round(float(growth["rent_rub_yoy"].corr(growth[f"{column}_yoy"])), 2)
                if len(growth) > 2
                else float("nan"),
                "n": int(len(growth) if len(growth) > 2 else len(level)),
            }
        )
    return pd.DataFrame(rows, columns=["series", "corr_level", "corr_yoy", "n"])


def lead_lag(panel: pd.DataFrame, column: str, max_lag: int = 12) -> pd.DataFrame:
    """Корреляция приростов аренды с рядом, сдвинутым на `lag` месяцев назад.

    Положительный лаг — внешний ряд идёт раньше аренды (проверяем опережение).
    """
    if f"{column}_yoy" not in panel.columns:
        raise ConfigError(f"Нет ряда «{column}» в панели")
    rows = []
    for lag in range(0, max_lag + 1):
        pair = pd.DataFrame(
            {"rent": panel["rent_rub_yoy"], "ext": panel[f"{column}_yoy"].shift(lag)}
        ).dropna()
        rows.append(
            {
                "lag": lag,
                "corr": round(float(pair["rent"].corr(pair["ext"])), 2) if len(pair) > 2 else float("nan"),
                "n": int(len(pair)),
            }
        )
    return pd.DataFrame(rows, columns=["lag", "corr", "n"])


def rent_by_year(rent_index: pd.DataFrame) -> pd.DataFrame:
    """Средняя аренда по годам — чтобы сравнивать с годовым вводом жилья."""
    frame = rent_index[["month", "median"]].copy()
    frame["year"] = frame["month"].str.slice(0, 4).astype(int)
    grouped = frame.groupby("year", sort=True)["median"].agg(["mean", "count"]).reset_index()
    return grouped.rename(columns={"mean": "rent_rub", "count": "months"})
