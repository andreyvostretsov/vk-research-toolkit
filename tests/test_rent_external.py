import math

import pandas as pd
import pytest

from src.rent.config import ConfigError
from src.rent.external import (
    correlation_table,
    lead_lag,
    load_external,
    monthly_from_daily,
    monthly_panel,
    parse_cbr_monthly,
    parse_cpi_frames,
    parse_housing_annual,
    parse_key_rate_html,
    rent_by_year,
)


def test_parse_key_rate_html_reads_dates_and_rates():
    html = (
        "<table><tr><td>27.11.2026</td><td>14,00</td></tr>"
        "<tr><td>01.10.2021</td><td>6,75</td></tr></table>"
    )
    assert parse_key_rate_html(html) == [("27.11.2026", 14.0), ("01.10.2021", 6.75)]


def test_parse_key_rate_html_without_rows_raises():
    with pytest.raises(ConfigError):
        parse_key_rate_html("<table><tr><td>нет данных</td></tr></table>")


def test_monthly_from_daily_weights_rate_by_days():
    rows = [("01.01.2024", 10.0), ("16.01.2024", 20.0), ("01.02.2024", 5.0)]
    monthly = monthly_from_daily(rows)
    assert list(monthly["month"]) == ["2024-01", "2024-02"]
    assert monthly["rate_pct"].iloc[0] == pytest.approx((15 * 10 + 16 * 20) / 31)
    assert monthly["rate_pct"].iloc[1] == pytest.approx(5.0)


def test_parse_cbr_monthly_takes_region_row():
    frame = pd.DataFrame(
        [
            [None, None, None],
            ["Регион", "Январь 2019", "Февраль 2019"],
            ["Красноярский край", 9.87, 10.17],
        ]
    )
    parsed = parse_cbr_monthly(frame)
    assert list(parsed["month"]) == ["2019-01", "2019-02"]
    assert list(parsed["value"]) == [9.87, 10.17]


def test_parse_cbr_monthly_without_region_raises():
    frame = pd.DataFrame([["Регион", "Январь 2019"], ["Томская область", 9.0]])
    with pytest.raises(ConfigError) as exc:
        parse_cbr_monthly(frame)
    assert "Красноярский край" in str(exc.value)


def test_parse_housing_annual_understands_marked_years():
    frame = pd.DataFrame(
        [
            [None, None, None, None, None, None],
            ["Регион", 2021, "20221)", "20231)", "20241)", "20251)"],
            ["Красноярский край", 1.35, 1.396, 1.631, 1.489, 1.409],
        ]
    )
    parsed = parse_housing_annual(frame)
    assert list(parsed["year"]) == [2021, 2022, 2023, 2024, 2025]
    assert parsed["mln_m2"].iloc[2] == pytest.approx(1.631)


def test_parse_cpi_frames_reads_month_sheets():
    one = pd.DataFrame([[643, "Российская Федерация", 100.99], [40, "Красноярский край", 101.06]])
    two = pd.DataFrame([[643, "Российская Федерация", 100.5], [40, "Красноярский край", 101.09]])
    parsed = parse_cpi_frames({"01(2022)": one, "02(2022)": two})
    assert list(parsed["month"]) == ["2022-01", "2022-02"]
    assert list(parsed["pct_prev"]) == [101.06, 101.09]


def test_parse_cpi_frames_without_region_raises():
    frame = pd.DataFrame([[643, "Российская Федерация", 100.99]])
    with pytest.raises(ConfigError):
        parse_cpi_frames({"01(2022)": frame})


def test_load_external_points_to_fetch_script(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_external(tmp_path)
    assert "fetch_rent_external" in str(exc.value)


def test_load_external_merges_monthly_series(tmp_path):
    (tmp_path / "key_rate.csv").write_text("month,rate_pct\n2024-01,16.0\n2024-02,16.0\n", encoding="utf-8")
    (tmp_path / "mortgage_rate_krsk.csv").write_text(
        "month,rate_pct\n2024-01,10.0\n2024-02,10.5\n", encoding="utf-8"
    )
    (tmp_path / "cpi_krsk.csv").write_text("month,pct_prev\n2024-02,101.0\n", encoding="utf-8")
    (tmp_path / "housing_krsk.csv").write_text("year,mln_m2\n2024,1.5\n", encoding="utf-8")

    data = load_external(tmp_path)
    assert list(data.monthly["month"]) == ["2024-01", "2024-02"]
    assert data.monthly["cpi_pct_prev"].isna().tolist() == [True, False]
    assert data.housing["housing_mln_m2"].tolist() == [1.5]


def test_monthly_panel_discounts_rent_by_cpi():
    rent = pd.DataFrame({"month": ["2022-01", "2022-02"], "median": [20_000.0, 22_000.0]})
    external = pd.DataFrame(
        {"month": ["2022-01", "2022-02"], "key_rate_pct": [8.5, 9.5], "cpi_pct_prev": [100.0, 110.0]}
    )
    panel = monthly_panel(rent, external)
    assert panel["rent_index"].tolist() == pytest.approx([100.0, 110.0])
    assert panel["cpi_index"].tolist() == pytest.approx([100.0, 110.0])
    assert panel["rent_real_index"].tolist() == pytest.approx([100.0, 100.0])


def test_monthly_panel_without_external_keeps_rent():
    rent = pd.DataFrame({"month": ["2022-01"], "median": [20_000.0]})
    panel = monthly_panel(rent, pd.DataFrame(columns=["month", "key_rate_pct"]))
    assert panel["rent_rub"].tolist() == [20_000.0]
    assert math.isnan(panel["cpi_index"].iloc[0])


def test_correlation_table_marks_perfect_link():
    months = [f"2022-{m:02d}" for m in range(1, 15)]
    rent = pd.DataFrame({"month": months, "median": [10_000.0 + i * 500 for i in range(14)]})
    external = pd.DataFrame(
        {
            "month": months,
            "key_rate_pct": [5.0 + i for i in range(14)],
            "cpi_pct_prev": [101.0] * 14,
        }
    )
    table = correlation_table(monthly_panel(rent, external))
    key = table[table["series"] == "ключевая ставка"].iloc[0]
    assert key["corr_level"] == pytest.approx(1.0)


def test_lead_lag_finds_shifted_series():
    months = [f"2022-{m:02d}" for m in range(1, 27)]
    growth = [float(i % 5) for i in range(26)]
    panel = pd.DataFrame(
        {
            "month": months,
            "rent_rub_yoy": growth,
            "key_rate_pct_yoy": growth[1:] + [float("nan")],
        }
    )
    table = lead_lag(panel, "key_rate_pct", max_lag=2)
    assert table["lag"].tolist() == [0, 1, 2]
    assert table["corr"].iloc[1] == pytest.approx(1.0)


def test_lead_lag_without_series_raises():
    with pytest.raises(ConfigError):
        lead_lag(pd.DataFrame({"month": ["2022-01"], "rent_rub_yoy": [1.0]}), "cpi_index")


def test_rent_by_year_averages_months():
    rent = pd.DataFrame(
        {"month": ["2021-11", "2021-12", "2022-01"], "median": [10_000.0, 20_000.0, 30_000.0]}
    )
    grouped = rent_by_year(rent)
    assert grouped["year"].tolist() == [2021, 2022]
    assert grouped["rent_rub"].tolist() == [15_000.0, 30_000.0]
    assert grouped["months"].tolist() == [2, 1]
