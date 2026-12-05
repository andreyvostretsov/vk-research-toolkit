"""Дифференциальная лексика: чем район говорит о себе чаще остальных.

Лог-отношение шансов с априорным распределением Дирихле (Monroe, Colaresi,
Quinn, 2008; 2018): сглаживание тянет редкие фразы к нулю, поэтому в топ не
попадают слова, встреченные один раз.
"""

from __future__ import annotations

import math
import re
from collections import Counter

import pandas as pd

from src.rent.motives import normalize

DIFF_COLUMNS = ["group", "phrase", "log_odds", "z", "count_in", "count_out"]

_TOKEN_RE = re.compile(r"[а-яёa-z]+")


def _phrases(text: object, ngram: tuple[int, int]) -> list[str]:
    tokens = _TOKEN_RE.findall(normalize(text))
    phrases: list[str] = []
    for size in range(ngram[0], ngram[1] + 1):
        for start in range(len(tokens) - size + 1):
            phrases.append(" ".join(tokens[start : start + size]))
    return phrases


def differential_phrases(
    frame: pd.DataFrame,
    group_column: str = "district",
    target: str = "Свердловский",
    text_column: str = "text",
    ngram: tuple[int, int] = (2, 3),
    min_count: int = 20,
    limit: int = 50,
) -> pd.DataFrame:
    """Фразы, которые чаще встречаются в целевой группе, чем во всех остальных."""
    empty = pd.DataFrame(columns=DIFF_COLUMNS)
    if frame.empty or group_column not in frame.columns or text_column not in frame.columns:
        return empty
    inside = frame[group_column].astype(str) == str(target)
    if not inside.any():
        return empty
    counts_in: Counter[str] = Counter()
    counts_out: Counter[str] = Counter()
    tokens_in = tokens_out = 0
    for text, is_target in zip(frame[text_column], inside.to_numpy()):
        tokens = _TOKEN_RE.findall(normalize(text))
        if is_target:
            tokens_in += len(tokens)
            counts_in.update(_phrases(text, ngram))
        else:
            tokens_out += len(tokens)
            counts_out.update(_phrases(text, ngram))
    if not counts_in or not counts_out or not tokens_in or not tokens_out:
        return empty
    vocabulary = set(counts_in) | set(counts_out)
    total = tokens_in + tokens_out
    prior = {phrase: (counts_in[phrase] + counts_out[phrase]) * total / (total + 1) for phrase in vocabulary}
    prior_total = sum(prior.values())
    rows: list[dict[str, object]] = []
    for phrase in vocabulary:
        count_in, count_out = counts_in[phrase], counts_out[phrase]
        if count_in + count_out < min_count:
            continue
        alpha = prior[phrase]
        odds_in = (count_in + alpha) / (tokens_in + prior_total - count_in - alpha)
        odds_out = (count_out + alpha) / (tokens_out + prior_total - count_out - alpha)
        log_odds = math.log(odds_in / odds_out)
        error = math.sqrt(1 / (count_in + alpha) + 1 / (count_out + alpha))
        rows.append(
            {
                "group": str(target),
                "phrase": phrase,
                "log_odds": log_odds,
                "z": log_odds / error,
                "count_in": count_in,
                "count_out": count_out,
            }
        )
    if not rows:
        return empty
    table = pd.DataFrame(rows, columns=DIFF_COLUMNS)
    table = table.sort_values(["log_odds", "phrase"], ascending=[False, True], kind="mergesort")
    return table.head(limit).reset_index(drop=True)
