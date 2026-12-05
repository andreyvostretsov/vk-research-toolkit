import json
import shutil

from src.cli import build_parser, main

CONFIG_TEXT = """name: rent_fixture
timezone: Asia/Krasnoyarsk
period: {start: 2021-11-01, end: 2026-10-31}
groups: [besposrednika_krsk]
optional_groups: []
paths: {raw: data/rent/raw, out: data/rent/out, streets: data/rent/streets.csv, microdistricts: data/rent/microdistricts.csv}
validation: {monthly_price_min: 3000, monthly_price_max: 500000, area_min: 8, area_max: 300, min_ads_per_month: 30}
"""


def test_parser_recognizes_rent_subcommands():
    args = build_parser().parse_args(["rent", "report", "--config", "x/rent.yaml"])
    assert args.command == "rent" and args.rent_command == "report"


def test_missing_config_exit_2(capsys):
    code = main(["rent", "build", "--config", "nope/rent.yaml"])
    assert code == 2
    assert "rent.yaml" in capsys.readouterr().err


def test_report_picks_up_audit_errors(tmp_path):
    project = tmp_path / "proj"
    (project / "data/rent/raw").mkdir(parents=True)
    shutil.copy("tests/fixtures/rent/posts.jsonl", project / "data/rent/raw/besposrednika_krsk.jsonl")
    (project / "data/rent/streets.csv").write_text(
        "street,district\nленина,Центральный\n", encoding="utf-8"
    )
    (project / "data/rent/microdistricts.csv").write_text(
        "microdistrict,district\n", encoding="utf-8"
    )
    config = project / "rent.yaml"
    config.write_text(CONFIG_TEXT, encoding="utf-8")
    assert main(["rent", "build", "--config", str(config)]) == 0

    out = project / "data/rent/out"
    (out / "audit_errors.json").write_text(
        json.dumps({"shares": {"price_rub": 0.01}}), encoding="utf-8"
    )
    assert main(["rent", "report", "--config", str(config)]) == 0
    quality = json.loads((out / "quality.json").read_text(encoding="utf-8"))
    assert quality["audit_errors"]["shares"]["price_rub"] == 0.01


def test_build_and_report_offline(tmp_path):
    project = tmp_path / "proj"
    (project / "data/rent/raw").mkdir(parents=True)
    shutil.copy("tests/fixtures/rent/posts.jsonl", project / "data/rent/raw/besposrednika_krsk.jsonl")
    (project / "data/rent/streets.csv").write_text(
        "street,district\nленина,Центральный\n", encoding="utf-8"
    )
    (project / "data/rent/microdistricts.csv").write_text(
        "microdistrict,district\n", encoding="utf-8"
    )
    config = project / "rent.yaml"
    config.write_text(CONFIG_TEXT, encoding="utf-8")

    assert main(["rent", "build", "--config", str(config)]) == 0
    assert (project / "data/rent/out/ads.csv").exists()
    assert main(["rent", "report", "--config", str(config)]) == 0
    assert (project / "data/rent/out/rent_monthly.csv").exists()
    assert (project / "data/rent/out/rent_motives_district.csv").exists()
    assert (project / "data/rent/out/motives_quality.json").exists()


def test_motives_command_is_registered():
    parser = build_parser()
    action = next(a for a in parser._actions if getattr(a, "choices", None) and "rent" in a.choices)
    rent_parser = action.choices["rent"]
    sub = next(a for a in rent_parser._actions if getattr(a, "choices", None))
    assert "motives" in sub.choices
