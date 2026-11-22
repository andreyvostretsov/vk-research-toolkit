import shutil
from pathlib import Path

from src.pipeline import run_pipeline
from src.project import ProjectProfile

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def test_pipeline_smoke(tmp_path: Path):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project)
    profile = ProjectProfile.from_yaml(project / "project.yaml")
    result = run_pipeline(profile)
    assert len(result["documents"]) >= 1
    assert (project / "output" / "documents_enriched.csv").exists()
    assert (project / "output" / "metrics.json").exists()


def test_empty_input_writes_empty_outputs(tmp_path: Path):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project)
    (project / "input.csv").write_text("datetime,author,group,comment\n", encoding="utf-8")
    profile = ProjectProfile.from_yaml(project / "project.yaml")
    run_pipeline(profile)
    assert (project / "output" / "metrics.json").exists()
