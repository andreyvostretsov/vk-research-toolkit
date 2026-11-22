import shutil
from pathlib import Path

from src.cli import build_parser, main

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def test_parser_has_all_subcommands():
    parser = build_parser()
    assert parser.parse_args(["discover", "--project", "x"]).command == "discover"
    assert parser.parse_args(["collect", "--project", "x"]).command == "collect"
    assert parser.parse_args(["analyze", "--project", "x"]).command == "analyze"


def test_analyze_runs_project(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project)
    code = main(["analyze", "--project", str(project)])
    assert code == 0
    assert (project / "output" / "documents_enriched.csv").exists()


def test_missing_project_returns_2(tmp_path):
    assert main(["analyze", "--project", str(tmp_path / "missing")]) == 2
