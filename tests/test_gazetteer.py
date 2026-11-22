from pathlib import Path

import pandas as pd

from src.gazetteer import (
    add_entities_column,
    entity_frequency,
    extract_entities,
)
from src.profiles import Gazetteer, GazetteerEntry

MIGRATION = Path(__file__).parents[1] / "projects" / "migration_georgia"


def test_extract_entities_handles_russian_inflections():
    gazetteer = Gazetteer.from_yaml(MIGRATION / "gazetteer.yaml")
    names = extract_entities("Живу в Тбилиси, ездил в Батуми и Рустави", gazetteer)
    assert names == ["Tbilisi", "Batumi", "Rustavi"]


def test_custom_gazetteer_has_no_georgia_fallback():
    gazetteer = Gazetteer(
        entries=(GazetteerEntry("Berlin", "city", None, ("berlin", "берлин")),)
    )
    assert extract_entities("Переехал в Берлин", gazetteer) == ["Berlin"]
    assert extract_entities("Живу в Тбилиси", gazetteer) == []


def test_empty_text_and_empty_frame():
    gazetteer = Gazetteer(entries=())
    assert extract_entities("", gazetteer) == []
    frame = pd.DataFrame({"text": ["Просто текст"]})
    result = add_entities_column(frame, gazetteer)
    assert result["entities"].iloc[0] == []
    frequency = entity_frequency(result, gazetteer)
    assert frequency.empty
    assert list(frequency.columns) == ["entity", "type", "parent", "count", "share"]
