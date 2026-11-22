from __future__ import annotations

from pathlib import Path

from src.config import PipelineConfig
from src.pipeline import run_pipeline


def test_pipeline_smoke(tmp_path: Path):
    fixture = Path(__file__).parent / "fixtures" / "smoke.csv"
    config = PipelineConfig(
        input_path=str(fixture),
        output_dir=str(tmp_path / "output"),
        interim_dir=str(tmp_path / "interim"),
        aggregation_mode="message",
        min_text_length=2,
        n_topics=2,
        embedding_backend="tfidf",
        save_interim_parquet=False,
        make_plots=False,
        random_state=42,
    )
    result = run_pipeline(config)
    assert len(result["documents"]) >= 1
    assert (tmp_path / "output" / "documents_enriched.csv").exists()
    assert (tmp_path / "output" / "metrics.json").exists()
