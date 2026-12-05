"""Разложение разрыва между районами по Оахаки—Блайндеру.

Двухчастное разложение: состав (площадь и комнатность в другом районе) против
остатка, который составом не объясняется. Остаток — главный результат: это
надбавка (или скидка) за сам район. Доверительный интервал — бутстрэп по
месяцам: объявления одного месяца зависят от одного рынка, поэтому
пересэмплировать отдельные строки нельзя.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.rent.hedonic import _dummies, analysis_sample

GAP_COLUMNS = [
    "pair",
    "window",
    "sample",
    "gap_pct",
    "explained_pct",
    "unexplained_pct",
    "lo_pct",
    "hi_pct",
    "n_a",
    "n_b",
    "thin",
]

# Меньше тысячи объявлений в районе (признаков на район) — разложение слишком шумное, чтобы его печатать.
MIN_DISTRICT_ROWS = 1000


def _features(frame: pd.DataFrame) -> np.ndarray:
    """Матрица признаков: логарифм площади и дамми комнатности (комнат не больше четырёх)."""
    rooms = frame["rooms"].clip(upper=4).astype(int).astype(str)
    parts = [
        pd.DataFrame({"log_area": np.log(frame["area_m2"].to_numpy(dtype=float))}, index=frame.index),
        _dummies(rooms.to_frame(), "rooms"),
    ]
    return pd.concat(parts, axis=1).to_numpy(dtype=float)


def _ols(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    design = np.column_stack([np.ones(len(x)), x])
    return np.linalg.lstsq(design, y, rcond=None)[0]


def _total_gap(y: np.ndarray, x: np.ndarray, group_a: np.ndarray, beta_star: np.ndarray) -> tuple[float, float]:
    """Полный разрыв в лог-пунктах и объяснённая составом часть."""
    x_a, x_b = x[group_a], x[~group_a]
    beta_a = _ols(y[group_a], x_a)
    beta_b = _ols(y[~group_a], x_b)
    total = float((beta_a[0] + x_a.mean(axis=0) @ beta_a[1:]) - (beta_b[0] + x_b.mean(axis=0) @ beta_b[1:]))
    explained = float((x_a.mean(axis=0) - x_b.mean(axis=0)) @ beta_star)
    return total, explained


def _explained_pct(total: float, explained: float) -> float:
    if not np.isfinite(total) or total == 0:
        return float("nan")
    return explained / total * 100


def decompose_gap(
    ads: pd.DataFrame,
    district_a: str,
    district_b: str,
    window: tuple[str, str] | None = None,
    boot: int = 2000,
    seed: int = 20261205,
    min_rows: int = MIN_DISTRICT_ROWS,
    sample: str = "all",
) -> pd.DataFrame:
    """Разрыв между районами А и Б: процент, объяснённая доля и интервал по месяцам.

    `gap_pct` — насколько район А дороже Б при текущем составе объявлений;
    `explained_pct` — какая часть разрыва объясняется составом (площадь, комнаты).
    `min_rows` опускают ниже порога только для проверки чувствительности: такая
    строка помечается `thin` и в выводы не идёт.
    """
    frame = analysis_sample(ads)
    if frame.empty:
        return pd.DataFrame(columns=GAP_COLUMNS)
    frame = frame[frame["district"].astype(str).isin([str(district_a), str(district_b)])]
    if window is not None:
        frame = frame[(frame["month"].astype(str) >= window[0]) & (frame["month"].astype(str) <= window[1])]
    group_a = (frame["district"].astype(str) == str(district_a)).to_numpy()
    n_a, n_b = int(group_a.sum()), int((~group_a).sum())
    if n_a < min_rows or n_b < min_rows:
        return pd.DataFrame(columns=GAP_COLUMNS)
    y = np.log(frame["price_rub"].to_numpy(dtype=float))
    x = _features(frame)
    pooled = _ols(y, np.column_stack([x, group_a.astype(float)]))
    beta_star = pooled[1 : 1 + x.shape[1]]
    total, explained = _total_gap(y, x, group_a, beta_star)
    point = _explained_pct(total, explained)

    months = frame["month"].astype(str).to_numpy()
    unique_months = np.unique(months)
    positions = {month: np.flatnonzero(months == month) for month in unique_months}
    rng = np.random.default_rng(seed)
    draws: list[float] = []
    for _ in range(int(boot)):
        picks = rng.choice(unique_months, size=len(unique_months), replace=True)
        index = np.concatenate([positions[month] for month in picks])
        value = _explained_pct(*_total_gap(y[index], x[index], group_a[index], beta_star))
        if np.isfinite(value):
            draws.append(value)
    lo, hi = (float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))) if draws else (float("nan"), float("nan"))

    row = {
        "pair": f"{district_a} — {district_b}",
        "window": f"{window[0]}..{window[1]}" if window is not None else "all",
        "sample": sample,
        "gap_pct": float((np.exp(total) - 1) * 100),
        "explained_pct": point,
        "unexplained_pct": 100 - point,
        "lo_pct": lo,
        "hi_pct": hi,
        "n_a": n_a,
        "n_b": n_b,
        "thin": bool(n_a < MIN_DISTRICT_ROWS or n_b < MIN_DISTRICT_ROWS),
    }
    return pd.DataFrame([row], columns=GAP_COLUMNS)
