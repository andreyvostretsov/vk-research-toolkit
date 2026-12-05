"""Выборка объявлений для ручной разметки мотивов и кодовая книга.

Скрипт не входит в конвейер: он готовит 200 объявлений и печатает размеры страт.
Разметку автор выполняет вслепую дважды, затем `score_motives_validation.py`
считает каппу и точность словаря.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rent.agreement import model_answers, sample_for_coding, write_codebook

OUT = Path("projects/krasnoyarsk_rent/data/rent/out")
SIZE = 200
SEED = 20261205


def main() -> None:
    ads = pd.read_csv(OUT / "ads_clean.csv", dtype={"post_id": str}, low_memory=False)
    sample = sample_for_coding(ads, size=SIZE, seed=SEED)
    sample_path = OUT / "motives_coding_sample.csv"
    sample.to_csv(sample_path, index=False, encoding="utf-8")
    answers_path = OUT / "motives_coding_model.csv"
    model_answers(sample).to_csv(answers_path, index=False, encoding="utf-8")
    codebook = write_codebook(OUT / "motives_codebook.md")
    print(f"выборка: {len(sample)} объявлений -> {sample_path}")
    print(f"ответы словаря (не открывать до разметки) -> {answers_path}")
    print(f"кодовая книга -> {codebook}")
    strata = sample.groupby(["district", "month"]).size().rename("n").reset_index()
    print(strata.to_string(index=False))


if __name__ == "__main__":
    main()
