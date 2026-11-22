from __future__ import annotations

import pandas as pd

from src.toponyms import add_toponyms_column, extract_toponyms, toponym_frequency


def test_extract_toponyms_finds_russian_and_english_aliases():
    names = extract_toponyms("Живу в Бангкоке, ездил на Пхукет и в Паттайю")
    assert "Bangkok" in names
    assert "Phuket" in names
    assert "Pattaya" in names


def test_toponym_frequency_handles_empty_arrays():
    frame = pd.DataFrame({"text": ["Просто сообщение без места", "Ещё одно"]})
    enriched = add_toponyms_column(frame)
    result = toponym_frequency(enriched)
    assert result.empty
    assert list(result.columns) == ["toponym", "type", "parent_city", "count", "share"]
