import shutil
from pathlib import Path

from src.pipeline import run_pipeline
from src.project import ProjectProfile

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def test_pipeline_writes_generic_outputs(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(FIXTURE, root)
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    result = run_pipeline(profile)
    assert len(result["documents"]) == 3
    assert (root / "output" / "documents_enriched.csv").exists()
    assert (root / "output" / "label_topic_distribution.csv").exists()
    assert (root / "output" / "entity_frequency.csv").exists()
    assert (root / "output" / "metrics.json").exists()


def test_disabled_analysis_is_not_written(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(FIXTURE, root)
    text = (root / "project.yaml").read_text(encoding="utf-8")
    (root / "project.yaml").write_text(
        text.replace(
            "analysis: [topic_distribution, label_distribution, entity_frequency]",
            "analysis: [topic_distribution]",
        ),
        encoding="utf-8",
    )
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    run_pipeline(profile)
    assert not (root / "output" / "label_topic_distribution.csv").exists()
