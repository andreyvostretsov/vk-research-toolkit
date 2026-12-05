import numpy as np
import pandas as pd
import pytest

from src.rent.hedonic import (
    FEATURES,
    add_features,
    analysis_sample,
    area_curve,
    effect_table,
    motive_effects,
    rooms_premium,
    variance_decomposition,
)


def synthetic(effect: float = 0.10, months: int = 24, per_month: int = 40, flag_word: str = "без мебели"):
    """Цена построена по формуле exp(0.45*ln(площадь) + effect*флаг)."""
    rng = np.random.default_rng(0)
    rows = []
    for index in range(months):
        month = str(pd.Period("2023-01", freq="M") + index)
        for k in range(per_month):
            area = float(rng.uniform(25, 60))
            rooms = 1 if area < 38 else (2 if area < 55 else 3)
            district = "Центральный" if k % 2 else "Советский"
            flagged = k % 3 == 0
            text = "Сдам квартиру" + (f", {flag_word}" if flagged else ", с мебелью")
            price = 2500 * np.exp(0.45 * np.log(area) + effect * flagged + 0.5)
            rows.append(
                {
                    "post_id": f"{month}-{k}",
                    "month": month,
                    "date": f"{month}-01",
                    "text": text,
                    "price_rub": price,
                    "area_m2": area,
                    "rooms": rooms,
                    "district": district,
                    "segment": "apartment",
                }
            )
    return pd.DataFrame(rows)


def test_add_features_flags_known_phrases():
    frame = add_features(synthetic())
    assert set(FEATURES) <= set(frame.columns)
    assert frame["без мебели"].dtype == bool
    assert frame["без мебели"].sum() > 0


def test_analysis_sample_drops_rows_without_area():
    frame = synthetic()
    frame.loc[0, "area_m2"] = None
    frame.loc[1, "price_rub"] = 10
    sample = analysis_sample(frame)
    assert len(sample) == len(frame) - 2


def test_effect_table_recovers_known_effect():
    table = effect_table(synthetic(effect=0.10), features=["без мебели"])
    row = table.set_index("feature").loc["без мебели"]
    assert row["effect_pct"] == pytest.approx((np.exp(0.10) - 1) * 100, abs=1e-6)
    assert row["n"] == int(add_features(synthetic())["без мебели"].sum())


def test_effect_table_returns_row_per_feature():
    table = effect_table(synthetic(), features=["без мебели", "евроремонт"])
    assert list(table["feature"]) == ["без мебели", "евроремонт"]


def test_variance_decomposition_grows():
    table = variance_decomposition(synthetic())
    assert list(table["step"]) == ["month", "area", "rooms", "district"]
    assert table["r2"].is_monotonic_increasing
    assert table["r2"].iloc[0] < table["r2"].iloc[-1]


def test_area_curve_skips_small_bins():
    frame = synthetic(months=1, per_month=400)
    curve = area_curve(frame, step=10.0, min_n=50)
    assert len(curve) > 0
    assert curve["n"].min() >= 50
    assert curve["median_per_m2"].is_monotonic_decreasing


def test_rooms_premium_recovers_known_effect():
    frame = synthetic()
    area = frame["area_m2"].to_numpy()
    frame["price_rub"] = 2500 * np.exp(0.45 * np.log(area) + 0.12 * (frame["rooms"] == 2))
    table = rooms_premium(frame).set_index("rooms")
    assert table.loc[2, "effect_pct"] == pytest.approx((np.exp(0.12) - 1) * 100, abs=1e-6)
    assert 2 in table.index


def test_empty_frame_gives_empty_tables():
    empty = pd.DataFrame(columns=["month", "text", "price_rub", "area_m2", "rooms", "district", "segment"])
    assert effect_table(empty).empty
    assert variance_decomposition(empty).empty
    assert area_curve(empty).empty
    assert rooms_premium(empty).empty
    assert motive_effects(empty).empty


def motive_frame():
    """Надбавка за парковку 15% при равной площади, комнатности, районе и месяце."""
    rng = np.random.default_rng(7)
    rows = []
    for month in ("2025-01", "2025-02"):
        for district in ("А", "Б"):
            for parking in (False, True):
                for _ in range(60):
                    area = rng.uniform(30, 60)
                    price = 20000 * (area / 40) * (1.15 if parking else 1.0) * (1.05 if district == "А" else 1.0)
                    rows.append(
                        {
                            "month": month,
                            "district": district,
                            "rooms": 1,
                            "area_m2": area,
                            "price_rub": price * rng.uniform(0.97, 1.03),
                            "segment": "apartment",
                            "text": "парковка во дворе" if parking else "тихий двор",
                        }
                    )
    return pd.DataFrame(rows)


def test_parking_premium_is_recovered():
    table = motive_effects(motive_frame(), codes=["parking"])
    row = table.iloc[0]
    assert row["n"] == 240
    assert 10 < row["effect_pct"] < 20


def test_template_posts_are_ignored():
    """Шаблонная публикация не может назвать мотив, поэтому в оценку не входит."""
    frame = motive_frame()
    expensive = frame.head(200).copy()
    expensive["text"] = "Цена: 20000 Адрес: Мира ☎ 8-900"
    expensive["price_rub"] = expensive["price_rub"] * 2
    table = motive_effects(pd.concat([frame, expensive], ignore_index=True), codes=["parking"])
    assert 10 < table.iloc[0]["effect_pct"] < 20


def test_effects_can_show_the_all_ads_sensitivity():
    frame = motive_frame()
    expensive = frame.head(200).copy()
    expensive["text"] = "Цена: 20000 Адрес: Мира ☎ 8-900"
    expensive["price_rub"] = expensive["price_rub"] * 2
    table = motive_effects(
        pd.concat([frame, expensive], ignore_index=True), codes=["parking"], kind=None
    )
    row = table.iloc[0]
    assert row["sample"] == "all"
    assert row["n"] == 240
    assert row["effect_pct"] < 0
