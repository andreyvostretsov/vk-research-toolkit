import shutil
from pathlib import Path

from src.pipeline import run_pipeline
from src.project import ProjectProfile

PROJECT = Path(__file__).parents[1] / "projects" / "migration_georgia"


def test_migration_project_runs_on_fixture(tmp_path):
    root = tmp_path / "migration"
    shutil.copytree(PROJECT, root)
    shutil.copy(
        Path(__file__).parent / "fixtures" / "smoke.csv",
        root / "data" / "processed" / "vk_comments.csv",
    )
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    run_pipeline(profile)
    assert (root / "data" / "output" / "label_driver_distribution.csv").exists()
    assert (root / "data" / "output" / "entity_frequency.csv").exists()
