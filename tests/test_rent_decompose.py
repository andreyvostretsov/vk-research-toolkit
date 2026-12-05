"""Разложение разрыва между районами: сколько даёт состав, сколько — сам район."""

import numpy as np
import pandas as pd
import pytest

from src.rent.decompose import decompose_gap


def level_gap():
    """Одинаковые площади, но район А дороже на 20% за тот же метр."""
    rng = np.random.default_rng(11)
    rows = []
    for month in (f"2025-{m:02d}" for m in range(1, 7)):
        for _ in range(200):
            area = rng.normal(40, 5)
            for district, base in (("А", 1.20), ("Б", 1.00)):
                rows.append(
                    {
                        "month": month,
                        "district": district,
                        "rooms": 1,
                        "area_m2": area,
                        "price_rub": 22000 * (area / 40) * base,
                        "segment": "apartment",
                        "text": "квартира",
                    }
                )
    return pd.DataFrame(rows)


def size_gap():
    """Цена метра одна, но в районе Б квартиры крупнее — разрыв целиком от состава."""
    rng = np.random.default_rng(13)
    rows = []
    for month in (f"2025-{m:02d}" for m in range(1, 7)):
        for district, size in (("А", 34), ("Б", 44)):
            for _ in range(200):
                area = rng.normal(size, 5)
                rows.append(
                    {
                        "month": month,
                        "district": district,
                        "rooms": 1,
                        "area_m2": area,
                        "price_rub": 22000 * (area / 40) * rng.uniform(0.97, 1.03),
                        "segment": "apartment",
                        "text": "квартира",
                    }
                )
    return pd.DataFrame(rows)


def test_level_difference_is_unexplained():
    table = decompose_gap(level_gap(), "А", "Б", boot=50)
    row = table.iloc[0]
    assert row["n_a"] == 1200 and row["n_b"] == 1200
    assert row["gap_pct"] == pytest.approx(20.0, abs=1.0)
    assert abs(row["explained_pct"]) < 5
    assert row["lo_pct"] <= row["explained_pct"] <= row["hi_pct"]


def test_size_difference_is_explained_by_composition():
    table = decompose_gap(size_gap(), "А", "Б", boot=50)
    row = table.iloc[0]
    assert row["explained_pct"] > 90
    assert row["lo_pct"] < row["hi_pct"]


def test_window_trims_months():
    table = decompose_gap(level_gap(), "А", "Б", window=("2025-01", "2025-05"), boot=20)
    row = table.iloc[0]
    assert row["n_a"] == 1000 and row["n_b"] == 1000
    assert row["window"] == "2025-01..2025-05"
