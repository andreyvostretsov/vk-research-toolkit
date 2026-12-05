"""Дифференциальная лексика: чем район говорит о себе чаще остальных."""

import pandas as pd

from src.rent.diffwords import differential_phrases


def corpus():
    texts = []
    for _ in range(40):
        texts.append(("А", "рядом школа и тихий двор"))
    for _ in range(40):
        texts.append(("Б", "рядом парковка и новый дом"))
    return pd.DataFrame(texts, columns=["district", "text"])


def test_planted_vocabulary_of_target_is_on_top():
    table = differential_phrases(corpus(), target="А", min_count=10)
    assert list(table.columns) == ["group", "phrase", "log_odds", "z", "count_in", "count_out"]
    top = table.iloc[0]
    assert top["count_in"] == 40
    assert top["count_out"] == 0
    assert top["log_odds"] > 0
    assert "парковка" not in top["phrase"]


def test_min_count_drops_rare_phrases():
    assert differential_phrases(corpus(), target="А", min_count=41).empty


def test_empty_corpus_returns_empty_frame():
    empty = pd.DataFrame(columns=["district", "text"])
    assert differential_phrases(empty, target="А").empty
