import json

import pandas as pd

from src.rent.report import write_plots, write_readme, write_tables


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


def test_readme_mentions_asking_prices(tmp_path):
    path = write_readme(tmp_path, {"posts_total": 1}, None)
    text = path.read_text(encoding="utf-8")
    assert "запрашиваем" in text.lower()
