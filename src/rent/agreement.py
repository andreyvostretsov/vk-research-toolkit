"""Согласие кодировщиков и выборка объявлений для ручной проверки словаря."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

from src.rent.motives import FREE, MOTIVE_CODES, MOTIVES, OFFER, extract_motives, text_kind

KAPPA_COLUMNS = ["code", "n", "agreement", "kappa"]
SAMPLE_COLUMNS = ["post_id", "district", "month", "text"]


def _side(frame: pd.DataFrame, code: str, side: str) -> pd.Series:
    """Колонка кода после слияния: с суффиксом кодировщика, иначе — как есть."""
    suffixed = f"{code}_{side}"
    return frame[suffixed] if suffixed in frame.columns else frame[code]


def kappa_table(
    annotations_a: pd.DataFrame,
    annotations_b: pd.DataFrame,
    codes: Sequence[str],
) -> pd.DataFrame:
    """Доля совпадений и каппа Коэна по каждому коду для двух кодировщиков."""
    merged = annotations_a.merge(annotations_b, on="post_id", suffixes=("_a", "_b"))
    rows = []
    for code in codes:
        left = _side(merged, code, "a")
        right = _side(merged, code, "b")
        known = left.notna() & right.notna()
        left, right = left[known].to_numpy(), right[known].to_numpy()
        n = len(left)
        if n == 0:
            rows.append({"code": code, "n": 0, "agreement": float("nan"), "kappa": float("nan")})
            continue
        agreement = float((left == right).mean())
        if n < 2 or len(set(left)) < 2 and len(set(right)) < 2:
            kappa = 0.0
        else:
            kappa = float(cohen_kappa_score(left, right))
            if not np.isfinite(kappa):
                kappa = 0.0
        rows.append({"code": code, "n": n, "agreement": agreement, "kappa": kappa})
    return pd.DataFrame(rows, columns=KAPPA_COLUMNS)


def _quotas(sizes: list[int], wanted: int) -> list[int]:
    """Доли страт с минимумом одно объявление на страту, в сумме ровно `wanted`."""
    total = sum(sizes)
    if total == 0 or wanted <= 0:
        return [0] * len(sizes)
    quotas = [max(1, int(round(wanted * size / total))) for size in sizes]
    order = sorted(range(len(sizes)), key=lambda position: sizes[position], reverse=True)
    while sum(quotas) > wanted:
        for position in order:
            if quotas[position] > 1:
                quotas[position] -= 1
                break
        else:
            break
    position = 0
    while sum(quotas) < wanted and position < len(order):
        slot = order[position]
        if quotas[slot] < sizes[slot]:
            quotas[slot] += 1
        else:
            position += 1
    return quotas


def sample_for_coding(ads: pd.DataFrame, size: int = 200, seed: int = 20261205) -> pd.DataFrame:
    """Стратифицированная выборка свободных текстов для ручной разметки.

    Страты — район и год. В выборке уже лежит ответ словаря (`model_<код>`),
    а колонки кодов пустые: их заполняет кодировщик.
    """
    columns = SAMPLE_COLUMNS + [f"model_{code}" for code in MOTIVE_CODES] + list(MOTIVE_CODES)
    if ads.empty or "text" not in ads.columns:
        return pd.DataFrame(columns=columns)
    frame = ads[[text_kind(text) == FREE for text in ads["text"]]].copy()
    if frame.empty:
        return pd.DataFrame(columns=columns)
    frame["year"] = frame["month"].astype(str).str[:4] if "month" in frame.columns else ""
    if "district" not in frame.columns:
        frame["district"] = ""
    groups = list(frame.groupby(["district", "year"], sort=True).indices.items())
    sizes = [len(positions) for _, positions in groups]
    quotas = _quotas(sizes, min(int(size), len(frame)))
    rng = np.random.default_rng(seed)
    picked = [
        rng.choice(np.asarray(positions), size=min(quota, len(positions)), replace=False)
        for (_, positions), quota in zip(groups, quotas)
    ]
    result = frame.iloc[np.sort(np.concatenate(picked))].copy()
    hits = [
        {hit.code for hit in extract_motives(text) if hit.polarity == OFFER} for text in result["text"]
    ]
    for code in MOTIVE_CODES:
        result[f"model_{code}"] = [code in item for item in hits]
        result[code] = pd.NA
    return result[columns].reset_index(drop=True)


def summarize_validation(
    annotations: pd.DataFrame,
    codes: Sequence[str],
    threshold: float = 0.6,
) -> dict[str, object]:
    """Каппа между кодировщиками и точность словаря против первого кодировщика.

    `annotations` — длинная таблица: по строке на пару «объявление — кодировщик»,
    колонки кодов заполнены вручную, `model_<код>` — что нашёл словарь.
    """
    result: dict[str, object] = {"codes": {}, "low": []}
    if annotations.empty or "coder" not in annotations.columns:
        return result
    coders = sorted(str(value) for value in annotations["coder"].dropna().unique())
    first_rows = annotations[annotations["coder"].astype(str) == coders[0]]
    table = pd.DataFrame(index=list(codes), columns=["agreement", "kappa"], dtype=float)
    if len(coders) >= 2:
        second_rows = annotations[annotations["coder"].astype(str) == coders[1]]
        measured = kappa_table(first_rows, second_rows, list(codes)).set_index("code")
        table = measured.reindex(list(codes))
    entries: dict[str, dict[str, object]] = {}
    low: list[str] = []
    for code in codes:
        truth = pd.to_numeric(first_rows[code], errors="coerce") if code in first_rows.columns else pd.Series(dtype=float)
        model_column = f"model_{code}"
        if model_column in first_rows.columns:
            model = first_rows[model_column].fillna(False).astype(bool)
        else:
            model = pd.Series(False, index=first_rows.index)
        known = truth.notna()
        correct_hits = int(((model == 1) & (truth == 1) & known).sum())
        false_hits = int(((model == 1) & (truth == 0) & known).sum())
        missed = int(((model == 0) & (truth == 1) & known).sum())
        precision = correct_hits / (correct_hits + false_hits) if correct_hits + false_hits else float("nan")
        recall = correct_hits / (correct_hits + missed) if correct_hits + missed else float("nan")
        kappa = float(table.loc[code, "kappa"]) if code in table.index else float("nan")
        agreement = float(table.loc[code, "agreement"]) if code in table.index else float("nan")
        if not (kappa >= threshold):
            low.append(code)
        entries[code] = {
            "kappa": kappa,
            "agreement": agreement,
            "precision": round(precision, 3) if precision == precision else float("nan"),
            "recall": round(recall, 3) if recall == recall else float("nan"),
            "n": int(known.sum()),
        }
    result["codes"] = entries
    result["low"] = low
    return result


def write_codebook(path: Path | str, codes: Sequence[str] | None = None) -> Path:
    """Кодовая книга для ручной разметки: что считать мотивом и как читать полярность."""
    names = list(codes) if codes is not None else list(MOTIVE_CODES)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Кодовая книга мотивов",
        "",
        "Разметка по тексту объявления: назван мотив или нет. Мотив — то, ради чего",
        "жильцу стоило бы выбрать квартиру: школа рядом, парковка, мебель, отсутствие залога.",
        "",
        "Полярность: `offer` — мотив назван как удобство, `restriction` — как ограничение",
        "(«без животных», «требует ремонта»). Для разметки достаточно бинарного признака:",
        "мотив упомянут в любом роде.",
        "",
    ]
    for code in names:
        lines += [
            f"## {code}",
            "",
            "Срабатывает на: " + ", ".join(f"«{pattern}»" for pattern in MOTIVES[code]),
            "",
            "1 — мотив упомянут; 0 — не упомянут; пусто — не удалось решить.",
            "",
        ]
    target.write_text("\n".join(lines), encoding="utf-8")
    return target
