import pandas as pd

from src.rent.aggregate import (
    composition_table,
    district_table,
    index_table,
    monthly_table,
    quality_report,
    rooms_table,
    seasonality_table,
)


def frame():
    rows = []
    for month, prices, district in [
        ("2024-01", [30000, 32000, 34000], "Центральный"),
        ("2024-01", [20000, 21000], "Советский"),
        ("2024-07", [40000, 42000, 44000], "Центральный"),
    ]:
        for i, price in enumerate(prices):
            rows.append(
                {
                    "post_id": f"{month}-{district}-{i}",
                    "date": f"{month}-01",
                    "month": month,
                    "district": district,
                    "rooms": 1,
                    "area_m2": 40.0,
                    "price_rub": price,
                    "price_kind": "monthly",
                    "price_inferred": False,
                    "segment": "apartment",
                    "in_city": True,
                    "duplicate_of": None,
                    "is_daily": False,
                    "utilities_included": i == 0,
                    "owner_claim": i == 1,
                    "agent_claim": i == 2,
                }
            )
    return pd.DataFrame(rows)


def test_monthly_medians():
    table = monthly_table(frame())
    assert table.loc[0, "n"] == 5
    assert table.loc[0, "median"] == 30000
    assert table.loc[0, "median_per_m2"] == 750
    assert bool(table.loc[0, "below_threshold"])


def test_district_threshold():
    table = district_table(frame(), min_n=3)
    assert set(table["district"]) == {"Центральный"}


def seasonal_frame(trend: float = 0.0, bump_month: int | None = None, bump: float = 0.0, months: int = 36):
    rows = []
    for index in range(months):
        period = pd.Period("2023-01", freq="M") + index
        month = str(period)
        factor = bump if period.month == bump_month else 1.0
        price = 20000 * (1 + trend) ** index * factor
        for k in range(5):
            rows.append(
                {
                    "post_id": f"{month}-{k}",
                    "date": f"{month}-01",
                    "month": month,
                    "district": "Центральный",
                    "rooms": 1,
                    "area_m2": 40.0,
                    "price_rub": price,
                    "price_kind": "monthly",
                    "price_inferred": False,
                    "segment": "apartment",
                    "in_city": True,
                    "duplicate_of": None,
                    "is_daily": False,
                }
            )
    return pd.DataFrame(rows)


def test_seasonality_ignores_linear_trend():
    table = seasonality_table(seasonal_frame(trend=0.02))
    assert table.set_index("month_of_year")["median_deviation"].abs().max() < 0.01


def test_seasonality_finds_autumn_peak():
    table = seasonality_table(seasonal_frame(bump_month=9, bump=1.15))
    assert table.set_index("month_of_year")["median_deviation"].idxmax() == 9


def test_seasonality_needs_full_year():
    assert seasonality_table(seasonal_frame(months=6)).empty


def test_composition_shares():
    table = composition_table(frame())
    assert table.loc[0, "n"] == 5
    assert abs(table.loc[0, "share_owner"] - 0.4) < 1e-9


def test_index_basket():
    table = index_table(frame())
    assert table.loc[0, "n"] == 5


def test_quality_months_below_threshold_uses_clean_sample():
    rows = [dict(frame().iloc[0]) for _ in range(25)]
    for index, row in enumerate(rows):
        row["post_id"] = f"priced-{index}"
        row["month"] = "2024-01"
        row["price_rub"] = 30000 + index
    empty = [dict(frame().iloc[0]) for _ in range(10)]
    for index, row in enumerate(empty):
        row["post_id"] = f"empty-{index}"
        row["month"] = "2024-01"
        row["price_rub"] = None
        row["price_kind"] = "unknown"
    report = quality_report(pd.DataFrame(rows + empty), posts_total=35)
    assert report["months_below_threshold"] == ["2024-01"]


def test_composition_skips_rows_without_price_or_period():
    priced = [dict(frame().iloc[0]) for _ in range(5)]
    for index, row in enumerate(priced):
        row["post_id"] = f"priced-{index}"
    empty = [dict(frame().iloc[0]) for _ in range(5)]
    for index, row in enumerate(empty):
        row["post_id"] = f"empty-{index}"
        row["price_rub"] = None
        row["price_kind"] = "unknown"
        row["is_daily"] = False
        row["price_daily_rub"] = None
    table = composition_table(pd.DataFrame(priced + empty))
    assert table.loc[0, "n"] == 5


def test_quality_has_year_coverage_and_geo_conflicts():
    report = quality_report(frame(), posts_total=100)
    assert "parse_coverage_by_year" in report
    assert "geo_conflicts" in report
    assert report["parse_coverage_by_year"]["2024"]["ads"] == 8


def test_quality_keys():
    report = quality_report(frame(), posts_total=100)
    for key in (
        "posts_total",
        "ads_total",
        "ads_clean",
        "duplicate_share",
        "price_inferred_share",
        "district_coverage",
        "in_city_null_share",
    ):
        assert key in report
