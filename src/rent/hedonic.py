"""Что определяет ставку: признаки из текста, оценка и разложение разброса."""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

# Признаки, которые можно достать из текста объявления регулярным выражением.
# Порядок — от самых устойчивых к самым подозрительным (см. раздел 7 тетради).
FEATURES: dict[str, str] = {
    "без мебели": r"без мебел|без обстановк",
    "без ремонта": r"без ремонта|треб\w* ремонт",
    "евроремонт": r"евроремонт",
    "интернет": r"интернет|wi.?fi",
    "можно с детьми": r"с детьми|можно детям",
    "залог": r"залог|депозит",
}

EFFECT_COLUMNS = ["feature", "effect_pct", "lo_pct", "hi_pct", "n", "share"]
DECOMPOSITION_COLUMNS = ["step", "r2"]
CURVE_COLUMNS = ["area_from", "area_to", "n", "median_per_m2"]
ROOMS_COLUMNS = ["rooms", "effect_pct", "lo_pct", "hi_pct", "n"]

MIN_PRICE = 3000.0
MAX_PRICE = 600000.0
MIN_AREA = 8.0
MAX_AREA = 250.0


def add_features(ads: pd.DataFrame) -> pd.DataFrame:
    """Копия таблицы с булевыми колонками признаков (имена — ключи FEATURES)."""
    frame = ads.copy()
    text = frame["text"] if "text" in frame.columns else pd.Series("", index=frame.index)
    text = text.fillna("").astype(str)
    for name, pattern in FEATURES.items():
        frame[name] = text.str.contains(pattern, case=False, regex=True, na=False)
    return frame


def analysis_sample(ads: pd.DataFrame) -> pd.DataFrame:
    """Строки, на которых считается раздел: квартиры с ценой, площадью, комнатами и районом."""
    frame = add_features(ads)
    required = ["price_rub", "area_m2", "rooms", "district", "month"]
    if any(column not in frame.columns for column in required):
        return frame.iloc[0:0]
    frame = frame[frame["price_rub"].notna() & frame["area_m2"].notna()]
    frame = frame[frame["rooms"].notna() & frame["district"].notna()]
    if "segment" in frame.columns:
        frame = frame[frame["segment"] == "apartment"]
    price = pd.to_numeric(frame["price_rub"], errors="coerce")
    area = pd.to_numeric(frame["area_m2"], errors="coerce")
    frame = frame[(price > MIN_PRICE) & (price < MAX_PRICE) & (area > MIN_AREA) & (area < MAX_AREA)]
    frame = frame.assign(price_rub=price, area_m2=area)
    return frame


def _dummies(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    values = frame[column].astype(str)
    matrix = pd.get_dummies(values, prefix=column).astype(float)
    return matrix.iloc[:, 1:] if matrix.shape[1] > 1 else matrix


def _controls(frame: pd.DataFrame) -> pd.DataFrame:
    parts = [
        _dummies(frame, "month"),
        _dummies(frame["rooms"].clip(upper=4).astype(int).astype(str).rename("rooms").to_frame(), "rooms"),
        _dummies(frame, "district"),
    ]
    matrix = pd.concat(parts, axis=1)
    matrix["log_area"] = np.log(frame["area_m2"].to_numpy())
    return matrix


def _fit(y: np.ndarray, matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    design = np.column_stack([np.ones(len(matrix)), matrix])
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    residual = y - design @ beta
    n, k = design.shape
    if n <= k:
        return beta, np.full(beta.shape, np.nan), float("nan")
    inverse = np.linalg.pinv(design.T @ design)
    meat = design.T @ (design * (residual ** 2)[:, None])
    covariance = inverse @ meat @ inverse * n / (n - k)
    r2 = 1 - residual.var() / y.var() if y.var() else float("nan")
    return beta, np.sqrt(np.diag(covariance)), float(r2)


def effect_table(ads: pd.DataFrame, features: Sequence[str] | None = None) -> pd.DataFrame:
    """Эффект каждого признака по отдельности при контроле месяца, площади, комнат и района."""
    names = list(features) if features is not None else list(FEATURES)
    unknown = [name for name in names if name not in FEATURES]
    if unknown:
        raise KeyError(f"неизвестный признак: {unknown[0]}")
    frame = analysis_sample(ads)
    if frame.empty:
        return pd.DataFrame(columns=EFFECT_COLUMNS)
    base = _controls(frame)
    y = np.log(frame["price_rub"].to_numpy(dtype=float))
    rows = []
    for name in names:
        matrix = base.copy()
        matrix[name] = frame[name].to_numpy(dtype=float)
        beta, se, _ = _fit(y, matrix.to_numpy(dtype=float))
        effect, error = beta[-1], se[-1]
        rows.append(
            {
                "feature": name,
                "effect_pct": float((np.exp(effect) - 1) * 100),
                "lo_pct": float((np.exp(effect - 1.96 * error) - 1) * 100),
                "hi_pct": float((np.exp(effect + 1.96 * error) - 1) * 100),
                "n": int(frame[name].sum()),
                "share": float(frame[name].mean()),
            }
        )
    return pd.DataFrame(rows, columns=EFFECT_COLUMNS)


def variance_decomposition(ads: pd.DataFrame) -> pd.DataFrame:
    """Сколько разброса добавляет каждый следующий блок переменных."""
    frame = analysis_sample(ads)
    if frame.empty:
        return pd.DataFrame(columns=DECOMPOSITION_COLUMNS)
    y = np.log(frame["price_rub"].to_numpy(dtype=float))
    steps: list[tuple[str, list[pd.DataFrame]]] = [
        ("month", [_dummies(frame, "month")]),
        ("area", [_dummies(frame, "month"), pd.DataFrame({"log_area": np.log(frame["area_m2"].to_numpy())})]),
        (
            "rooms",
            [
                _dummies(frame, "month"),
                pd.DataFrame({"log_area": np.log(frame["area_m2"].to_numpy())}),
                _dummies(frame["rooms"].clip(upper=4).astype(int).astype(str).rename("rooms").to_frame(), "rooms"),
            ],
        ),
        (
            "district",
            [
                _dummies(frame, "month"),
                pd.DataFrame({"log_area": np.log(frame["area_m2"].to_numpy())}),
                _dummies(frame["rooms"].clip(upper=4).astype(int).astype(str).rename("rooms").to_frame(), "rooms"),
                _dummies(frame, "district"),
            ],
        ),
    ]
    rows = []
    for step, parts in steps:
        matrix = pd.concat(parts, axis=1)
        _, _, r2 = _fit(y, matrix.to_numpy(dtype=float))
        rows.append({"step": step, "r2": r2})
    return pd.DataFrame(rows, columns=DECOMPOSITION_COLUMNS)


def area_curve(ads: pd.DataFrame, step: float = 5.0, min_n: int = 50) -> pd.DataFrame:
    """Медианная цена метра по полосам площади."""
    frame = analysis_sample(ads)
    if frame.empty:
        return pd.DataFrame(columns=CURVE_COLUMNS)
    area = frame["area_m2"]
    start = float(np.floor(area.min() / step) * step)
    stop = float(np.ceil(area.max() / step) * step)
    edges = np.arange(start, stop + step, step)
    frame = frame.assign(per_m2=frame["price_rub"] / frame["area_m2"])
    rows = []
    for left, right in zip(edges[:-1], edges[1:]):
        part = frame[(frame["area_m2"] > left) & (frame["area_m2"] <= right)]
        if len(part) < min_n:
            continue
        rows.append(
            {
                "area_from": float(left),
                "area_to": float(right),
                "n": int(len(part)),
                "median_per_m2": float(part["per_m2"].median()),
            }
        )
    return pd.DataFrame(rows, columns=CURVE_COLUMNS)


def rooms_premium(ads: pd.DataFrame) -> pd.DataFrame:
    """Надбавка за комнату при равной площади: комнатность против однокомнатной."""
    frame = analysis_sample(ads)
    if frame.empty:
        return pd.DataFrame(columns=ROOMS_COLUMNS)
    rooms = frame["rooms"].clip(upper=4).astype(int).astype(str)
    names = sorted(rooms.unique())
    if "1" not in names:
        return pd.DataFrame(columns=ROOMS_COLUMNS)
    matrix = pd.concat(
        [
            _dummies(frame, "month"),
            _dummies(frame, "district"),
            pd.DataFrame({"log_area": np.log(frame["area_m2"].to_numpy())}),
            pd.get_dummies(rooms.rename("rooms"), prefix="r").astype(float).drop(columns=["r_1"]),
        ],
        axis=1,
    )
    y = np.log(frame["price_rub"].to_numpy(dtype=float))
    beta, se, _ = _fit(y, matrix.to_numpy(dtype=float))
    columns = list(matrix.columns)
    rows = []
    for level in [name for name in names if name != "1"]:
        position = columns.index(f"r_{level}") + 1
        effect, error = beta[position], se[position]
        rows.append(
            {
                "rooms": int(level),
                "effect_pct": float((np.exp(effect) - 1) * 100),
                "lo_pct": float((np.exp(effect - 1.96 * error) - 1) * 100),
                "hi_pct": float((np.exp(effect + 1.96 * error) - 1) * 100),
                "n": int((rooms == level).sum()),
            }
        )
    return pd.DataFrame(rows, columns=ROOMS_COLUMNS)
