import shutil
from pathlib import Path

import pytest

from src.profiles import ProfileError
from src.project import ProjectProfile

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def copy_project(tmp_path: Path) -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURE, target)
    return target


def test_paths_resolve_relative_to_project(tmp_path):
    root = copy_project(tmp_path)
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    assert profile.name == "minimal"
    assert profile.input_csv == root / "input.csv"
    assert profile.output_dir == root / "output"
    assert profile.raw_dir == root / "raw"


def test_unknown_enrichment_raises(tmp_path):
    root = copy_project(tmp_path)
    text = (root / "project.yaml").read_text(encoding="utf-8")
    (root / "project.yaml").write_text(
        text.replace(
            "enrichment: [topics, sentiment, labels, entities]",
            "enrichment: [topics, magic]",
        ),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError, match="magic"):
        ProjectProfile.from_yaml(root / "project.yaml")


def test_enabled_labels_without_file_raises(tmp_path):
    root = copy_project(tmp_path)
    (root / "labels.yaml").unlink()
    with pytest.raises(ProfileError, match="labels"):
        ProjectProfile.from_yaml(root / "project.yaml")
