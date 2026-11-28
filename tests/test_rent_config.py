from datetime import date
from pathlib import Path

import pytest

from src.rent.config import ConfigError, load_rent_config, repo_root

FIXTURE = "tests/fixtures/rent/rent.yaml"

FIXTURE_TEXT = """name: rent_fixture
timezone: Asia/Krasnoyarsk
period: {start: 2021-11-01, end: 2026-10-31}
groups: [besposrednika_krsk, arendav24]
optional_groups: [arenda_in_krasnoyarsk]
paths: {raw: data/rent/raw, out: data/rent/out, streets: data/rent/streets.csv, microdistricts: data/rent/microdistricts.csv}
validation: {monthly_price_min: 3000, monthly_price_max: 500000, area_min: 8, area_max: 300, min_ads_per_month: 30}
"""


def test_repo_root_finds_project_from_notebooks_dir():
    root = Path(__file__).resolve().parents[1]
    assert repo_root(root / "notebooks") == root


def test_repo_root_raises_outside_project(tmp_path):
    with pytest.raises(ConfigError):
        repo_root(tmp_path)


def test_loads_period_groups_and_resolves_paths():
    cfg = load_rent_config(FIXTURE)
    assert cfg.period.start == date(2021, 11, 1)
    assert cfg.period.end == date(2026, 10, 31)
    assert cfg.groups == ("besposrednika_krsk", "arendav24")
    assert cfg.optional_groups == ("arenda_in_krasnoyarsk",)
    assert cfg.raw_dir.name == "raw" and cfg.raw_dir.is_absolute()
    assert cfg.monthly_price_min == 3000


def test_paths_resolve_relative_to_config_file():
    from pathlib import Path

    cfg = load_rent_config(FIXTURE)
    expected = (Path(FIXTURE).parent / "data/rent/streets.csv").resolve()
    assert cfg.streets_csv == expected
    assert cfg.out_dir == (Path(FIXTURE).parent / "data/rent/out").resolve()


def test_rejects_unknown_timezone(tmp_path):
    bad = tmp_path / "rent.yaml"
    bad.write_text(FIXTURE_TEXT.replace("Asia/Krasnoyarsk", "Mars/Olympus"), encoding="utf-8")
    with pytest.raises(ConfigError, match="timezone"):
        load_rent_config(bad)


def test_rejects_empty_groups(tmp_path):
    bad = tmp_path / "rent.yaml"
    bad.write_text(
        FIXTURE_TEXT.replace("groups: [besposrednika_krsk, arendav24]", "groups: []"),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="groups"):
        load_rent_config(bad)
