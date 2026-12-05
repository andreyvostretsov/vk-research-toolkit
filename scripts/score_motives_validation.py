"""Оценка словаря мотивов по ручной разметке: каппа, точность, полнота.

Запускать после того, как автор разметил `motives_coding_sample.csv` дважды
(колонка `coder` — `a` и `b`). Пока второй разметки нет, скрипт говорит об этом
и ничего не пишет.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.rent.agreement import summarize_validation
from src.rent.motives import MOTIVE_CODES

OUT = Path("projects/krasnoyarsk_rent/data/rent/out")
SAMPLE = OUT / "motives_coding_sample.csv"
ANSWERS = OUT / "motives_coding_model.csv"
THRESHOLD = 0.6


def main() -> int:
    if not SAMPLE.is_file():
        print(f"Нет выборки: {SAMPLE}. Сначала запустите scripts/code_motives_sample.py.")
        return 2
    annotations = pd.read_csv(SAMPLE)
    if "coder" not in annotations.columns or annotations["coder"].dropna().nunique() < 2:
        print("Нужны две разметки: колонка coder со значениями двух кодировщиков.")
        return 2
    if ANSWERS.is_file():
        annotations = annotations.merge(pd.read_csv(ANSWERS), on="post_id", how="left")
    else:
        print(f"Нет ответов словаря: {ANSWERS}. Сначала запустите scripts/code_motives_sample.py.")
        return 2
    report = summarize_validation(annotations, list(MOTIVE_CODES), threshold=THRESHOLD)
    table = pd.DataFrame(report["codes"]).T.rename_axis("code").reset_index()
    print(table.to_string(index=False))
    print("Ниже порога:", ", ".join(report["low"]) or "нет")
    path = OUT / "motives_validation.json"
    payload = {**report, "threshold": THRESHOLD}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Отчёт: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
