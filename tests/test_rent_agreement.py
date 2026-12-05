"""Согласие кодировщиков и выборка объявлений для ручной проверки."""

import pandas as pd

from src.rent.agreement import (
    kappa_table,
    model_answers,
    sample_for_coding,
    summarize_validation,
    write_codebook,
)


def test_kappa_is_one_for_identical_annotations():
    a = pd.DataFrame({"post_id": [1, 2, 3], "pets": [1, 0, 1]})
    b = a.copy()
    table = kappa_table(a, b, ["pets"])
    assert table.iloc[0]["kappa"] == 1.0
    assert table.iloc[0]["agreement"] == 1.0


def test_kappa_drops_for_disagreement():
    a = pd.DataFrame({"post_id": [1, 2, 3, 4], "pets": [1, 1, 0, 0]})
    b = pd.DataFrame({"post_id": [1, 2, 3, 4], "pets": [0, 0, 1, 1]})
    assert kappa_table(a, b, ["pets"]).iloc[0]["kappa"] < 0.1


def test_sample_is_reproducible_and_free_only():
    frame = pd.DataFrame(
        {
            "post_id": range(8),
            "district": ["А"] * 4 + ["Б"] * 4,
            "month": ["2025-01"] * 8,
            "text": ["рядом школа", "рядом парк", "тихий двор", "балкон"] * 2,
        }
    )
    first = sample_for_coding(frame, size=4, seed=1)
    second = sample_for_coding(frame, size=4, seed=1)
    assert first["post_id"].tolist() == second["post_id"].tolist()
    assert len(first) == 4


def test_sample_skips_template_posts():
    frame = pd.DataFrame(
        {
            "post_id": [1, 2],
            "district": ["А", "А"],
            "month": ["2025-01", "2025-01"],
            "text": ["рядом школа", "Цена: 20000 Адрес: Мира ☎ 8-900"],
        }
    )
    sample = sample_for_coding(frame, size=2, seed=1)
    assert sample["post_id"].tolist() == [1]


def test_sample_is_blind_and_has_coder_column():
    frame = pd.DataFrame(
        {
            "post_id": [1, 2],
            "district": ["А", "А"],
            "month": ["2025-01", "2025-01"],
            "text": ["рядом школа", "тихий двор"],
        }
    )
    sample = sample_for_coding(frame, size=2, seed=1)
    assert "coder" in sample.columns
    assert "model_school" not in sample.columns
    assert sample["coder"].isna().all()


def test_model_answers_count_mentions_in_any_polarity():
    frame = pd.DataFrame(
        {
            "post_id": [1, 2],
            "district": ["А", "А"],
            "month": ["2025-01", "2025-01"],
            "text": ["Сдаётся только без животных", "рядом школа"],
        }
    )
    answers = model_answers(frame)
    assert bool(answers.loc[answers["post_id"] == 1, "model_pets"].item())
    assert bool(answers.loc[answers["post_id"] == 2, "model_school"].item())
    assert not bool(answers.loc[answers["post_id"] == 1, "model_school"].item())


def test_codebook_has_definition_and_examples(tmp_path):
    path = write_codebook(tmp_path / "codebook.md", ["pets"])
    text = path.read_text(encoding="utf-8")
    assert "животные" in text
    assert "Да:" in text and "Нет:" in text
    assert "coder" in text


def annotated():
    """Длинный формат: каждый пост размечен оба раза, «a» и «b»."""
    return pd.DataFrame(
        {
            "post_id": [1, 2, 3, 4, 1, 2, 3, 4],
            "coder": ["a", "a", "a", "a", "b", "b", "b", "b"],
            "pets": [1, 0, 1, 0, 1, 0, 1, 0],
            "model_pets": [1, 0, 1, 1, 1, 0, 1, 1],
        }
    )


def test_validation_reports_kappa_and_precision():
    report = summarize_validation(annotated(), ["pets"])
    assert report["codes"]["pets"]["kappa"] == 1.0
    assert report["codes"]["pets"]["precision"] == 0.667
    assert report["low"] == []


def test_disagreeing_coders_are_flagged_as_low():
    frame = annotated()
    frame.loc[2, "pets"] = 0
    report = summarize_validation(frame, ["pets"], threshold=0.9)
    assert "pets" in report["low"]
