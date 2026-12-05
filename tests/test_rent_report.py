import json
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from matplotlib.figure import Figure

from src.rent.clean import clean_ads
from src.rent.config import ConfigError
from src.rent.report import (
    composition_figure,
    districts_figure,
    drivers_figure,
    load_ads,
    mark_row,
    monthly_figure,
    quality_figure,
    recent_window,
    seasonality_figure,
    write_plots,
    write_motive_artifacts,
    write_readme,
    write_tables,
)

ROOT = Path(__file__).resolve().parents[1]


def test_load_ads_points_to_build_command(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_ads(tmp_path)
    assert "rent build" in str(exc.value)


def test_report_does_not_force_agg_inside_ipython():
    script = (
        "import sys, types\n"
        "sys.modules['IPython'] = types.ModuleType('IPython')\n"
        "import matplotlib; calls = []\n"
        "matplotlib.use = lambda *a, **k: calls.append(a)\n"
        "import src.rent.report\n"
        "assert not calls, calls\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_report_imports_without_jinja2():
    """jinja2 нужен только для Styler, а не для выгрузки таблиц и графиков."""
    script = (
        "import sys\n"
        "sys.modules['jinja2'] = None\n"
        "import src.rent.report\n"
        "print('ok')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def many(n=25):
    """Достаточно объявлений, чтобы район и месяц прошли порог в 20 штук."""
    frame = pd.concat([sample()] * n, ignore_index=True)
    frame["post_id"] = range(1, n + 1)
    frame["text"] = [f"Сдам 1-к квартиру номер {i}" for i in range(1, n + 1)]
    frame["price_rub"] = [30000.0 + i * 100 for i in range(1, n + 1)]
    return frame


def test_figures_return_figures_with_data():
    main = clean_ads(many())
    monthly = monthly_figure(main)
    assert isinstance(monthly, Figure)
    assert monthly.axes[0].get_title()
    assert districts_figure(main).axes[0].get_lines()
    assert isinstance(seasonality_figure(main), Figure)
    assert composition_figure(many()).axes[0].get_lines()


def test_seasonality_figure_draws_bars_for_full_years():
    rows = []
    for index in range(24):
        period = pd.Period("2024-01", freq="M") + index
        price = 20000 * (1.015 ** index) * (1.10 if period.month == 9 else 1.0)
        rows.append(
            {
                "post_id": f"s{index}",
                "date": f"{period}-01",
                "month": str(period),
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
    fig = seasonality_figure(pd.DataFrame(rows))
    assert len(fig.axes[0].patches) == 12


def test_quality_figure_draws_three_panels():
    main = clean_ads(many())
    fig = quality_figure(main)
    assert len(fig.axes) == 3
    assert fig.axes[0].get_title() and fig.axes[2].get_title()


def test_drivers_figure_draws_three_panels():
    panel = pd.DataFrame(
        {
            "month": ["2022-01", "2022-02", "2022-03"],
            "rent_rub": [20_000.0, 21_000.0, 22_000.0],
            "rent_index": [100.0, 105.0, 110.0],
            "cpi_index": [100.0, 102.0, 104.0],
            "rent_real_index": [100.0, 102.9, 105.8],
            "key_rate_pct": [8.5, 9.5, 20.0],
            "mortgage_rate_pct": [8.3, 8.5, 9.0],
        }
    )
    housing = pd.DataFrame({"year": [2022], "housing_mln_m2": [1.396]})
    fig = drivers_figure(panel, housing)
    assert isinstance(fig, Figure)
    assert len(fig.axes) == 4
    assert fig.axes[0].get_lines()


def sample():
    return pd.DataFrame(
        [
            {
                "post_id": 1,
                "date": "2024-01-01",
                "month": "2024-01",
                "group_id": -1,
                "group_screen": "besposrednika_krsk",
                "text": "Сдам",
                "price_rub": 30000.0,
                "price_kind": "monthly",
                "area_m2": 40.0,
                "rooms": 1,
                "segment": "apartment",
                "district": "Центральный",
                "in_city": True,
                "duplicate_of": None,
                "is_daily": False,
                "utilities_included": False,
                "owner_claim": True,
                "agent_claim": False,
            }
        ]
    )


def test_writes_tables_and_quality(tmp_path):
    paths = write_tables(sample(), tmp_path, {"posts_total": 1})
    assert (tmp_path / "rent_monthly.csv").exists()
    assert (tmp_path / "ads.csv").exists()
    assert json.loads((tmp_path / "quality.json").read_text(encoding="utf-8"))["posts_total"] == 1
    assert "rent_monthly" in paths


def test_writes_validation_for_optional_group(tmp_path):
    df = sample()
    df["group_screen"] = "arenda_in_krasnoyarsk"
    df["month"] = "2025-03"
    df["date"] = "2025-03-01"
    write_tables(df, tmp_path, {"posts_total": 1}, optional_groups=("arenda_in_krasnoyarsk",))
    assert (tmp_path / "rent_validation.csv").exists()
    rows = pd.read_csv(tmp_path / "rent_validation.csv")
    assert list(rows["scope"]) == ["optional"]
    assert list(rows["month"]) == ["2025-03"]


def test_writes_four_png(tmp_path):
    files = write_plots(sample(), tmp_path)
    assert len(files) == 4
    assert all(path.stat().st_size > 1000 for path in files)


def test_writes_unknown_streets(tmp_path):
    df = sample()
    df["district"] = None
    df["text"] = "Сдам 1-к, ул. Копылова 10"
    write_tables(df, tmp_path, {"posts_total": 1})
    rows = pd.read_csv(tmp_path / "unknown_streets.csv")
    assert list(rows["street"]) == ["копылова"]


def test_writes_unknown_streets_when_text_is_missing(tmp_path):
    df = sample()
    df["district"] = None
    df["text"] = None
    write_tables(df, tmp_path, {"posts_total": 1})
    assert (tmp_path / "unknown_streets.csv").exists()


def _row(post_id, price, kind="monthly", daily=None, month="2024-01", **extra):
    row = {
        "post_id": post_id,
        "date": f"{month}-05",
        "month": month,
        "group_id": -1,
        "group_screen": "besposrednika_krsk",
        "text": "Сдам",
        "price_rub": price,
        "price_kind": kind,
        "price_daily_rub": daily,
        "area_m2": 40.0,
        "rooms": 1,
        "segment": "apartment",
        "district": "Центральный",
        "in_city": True,
        "duplicate_of": None,
        "is_daily": False,
        "utilities_included": False,
        "owner_claim": True,
        "agent_claim": False,
    }
    row.update(extra)
    return row


def test_daily_table_uses_daily_prices(tmp_path):
    ads = pd.DataFrame(
        [
            _row(1, None, "daily", 2700),
            _row(2, None, "daily", 3000),
            _row(3, 45000, "monthly", 3000),
        ]
    )
    write_tables(ads, tmp_path, {"posts_total": 3})
    daily = pd.read_csv(tmp_path / "rent_daily.csv")
    assert list(daily["n"]) == [3]
    assert list(daily["median"]) == [3000]


def test_rooms_segment_excludes_duplicates(tmp_path):
    ads = pd.DataFrame(
        [
            _row(1, 12000, segment="room", rooms=-1),
            _row(2, 12000, segment="room", rooms=-1, duplicate_of=1),
        ]
    )
    write_tables(ads, tmp_path, {"posts_total": 2})
    rooms = pd.read_csv(tmp_path / "rent_rooms_segment.csv")
    assert list(rooms["n"]) == [1]


def test_validation_uses_main_sample(tmp_path):
    ads = pd.DataFrame(
        [
            _row(1, 30000, month="2025-03"),
            _row(2, 30000, month="2025-03", duplicate_of=1),
            _row(3, 12000, month="2025-03", segment="room", rooms=-1),
            _row(4, 25000, month="2025-03", district="пригород", in_city=False),
        ]
    )
    write_tables(ads, tmp_path, {"posts_total": 4})
    validation = pd.read_csv(tmp_path / "rent_validation.csv")
    assert list(validation["n"]) == [1]
    assert list(validation["median"]) == [30000]


def test_readme_mentions_asking_prices(tmp_path):
    path = write_readme(tmp_path, {"posts_total": 1}, None)
    text = path.read_text(encoding="utf-8")
    assert "запрашиваем" in text.lower()


def test_mark_row_styles_only_named_row():
    frame = pd.DataFrame(
        {"2025": [1.0, 2.0, 3.0], "2026": [4.0, 5.0, 6.0]}, index=["a", "b", "c"]
    )
    html = mark_row(frame, "b").to_html()
    style = re.search(r"<style[^>]*>(.*?)</style>", html, re.S).group(1)
    assert sorted(set(re.findall(r"row(\d+)_col(\d+)", style))) == [("1", "0"), ("1", "1")]


def test_mark_row_styles_the_index_label_too():
    frame = pd.DataFrame({"2025": [1.0, 2.0, 3.0]}, index=["a", "b", "c"])
    html = mark_row(frame, "b").to_html()
    style = re.search(r"<style[^>]*>(.*?)</style>", html, re.S).group(1)
    assert "level0_row1" in style
    assert "level0_row0" not in style
    assert "level0_row2" not in style


def test_mark_row_raises_on_missing_label():
    frame = pd.DataFrame({"2025": [1.0]}, index=["a"])
    with pytest.raises(KeyError, match="нет такого"):
        mark_row(frame, "нет такого")


def test_mark_row_on_empty_frame_raises_key_error():
    with pytest.raises(KeyError):
        mark_row(pd.DataFrame(), "b")


def motives_frame():
    rows = []
    for district in ("А", "Б"):
        for month in ("2021-05", "2025-05"):
            for _ in range(5):
                rows.append(
                    {
                        "district": district,
                        "month": month,
                        "text": "рядом школа и парк",
                        "price_rub": 25000.0,
                        "area_m2": 40.0,
                        "rooms": 1,
                        "segment": "apartment",
                    }
                )
    return pd.DataFrame(rows)


def test_motive_artifacts_are_written(tmp_path):
    paths = write_motive_artifacts(motives_frame(), tmp_path)
    for key in (
        "motives_district",
        "motives_year",
        "motives_matrix",
        "restrictions",
        "phrases",
        "quality",
        "figure",
    ):
        assert paths[key].exists(), key
    quality = json.loads(paths["quality"].read_text(encoding="utf-8"))
    assert quality["free_texts"] == 20
    assert quality["codes"] == 12
    assert quality["thin_districts"] == ["А", "Б"]
    assert quality["no_district"] == 0
    assert paths["motives_matrix"].read_text(encoding="utf-8").startswith("district,")


def test_recent_window_covers_the_last_months():
    frame = pd.DataFrame({"month": ["2021-11", "2026-10", "2025-12"]})
    assert recent_window(frame, months=12) == ("2025-11", "2026-10")
    assert recent_window(frame) == ("2024-11", "2026-10")
    assert recent_window(pd.DataFrame({"month": []})) is None


def test_readme_lists_motive_artifacts(tmp_path):
    path = write_readme(tmp_path, {"posts_total": 1, "ads_total": 1}, None)
    text = path.read_text(encoding="utf-8")
    assert "rent_motives_district.csv" in text
    assert "rent_gap.csv" in text
