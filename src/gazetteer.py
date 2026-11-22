from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .profiles import Gazetteer, GazetteerEntry

_CYRILLIC_VOWELS = "аеёиоуыэюя"


def _normalize_text(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def _alias_pattern(alias: str) -> re.Pattern[str]:
    """Compile an alias, allowing common Russian case endings."""
    normalized = _normalize_text(alias)
    if re.search(r"[а-яё]", normalized) and len(normalized) >= 5:
        stem = normalized[:-1] if normalized[-1] in _CYRILLIC_VOWELS else normalized
        return re.compile(rf"(?<!\w){re.escape(stem)}[а-яё]{{0,3}}(?!\w)")
    return re.compile(rf"(?<!\w){re.escape(normalized)}(?!\w)")


@lru_cache(maxsize=8)
def _compiled(gazetteer: Gazetteer) -> tuple[tuple[str, tuple[re.Pattern[str], ...]], ...]:
    return tuple(
        (entry.name, tuple(_alias_pattern(alias) for alias in entry.aliases))
        for entry in gazetteer.entries
    )


def extract_entities(text: str, gazetteer: Gazetteer) -> list[str]:
    value = _normalize_text(text)
    if not value:
        return []
    return [
        name
        for name, patterns in _compiled(gazetteer)
        if any(pattern.search(value) for pattern in patterns)
    ]


def add_entities_column(
    df: pd.DataFrame,
    gazetteer: Gazetteer,
    text_column: str = "text",
) -> pd.DataFrame:
    result = df.copy()
    if text_column not in result:
        result["entities"] = [[] for _ in range(len(result))]
        return result
    result["entities"] = result[text_column].map(
        lambda value: extract_entities(value, gazetteer)
    )
    return result


def _parse_entities(value: object) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if str(item)]
    if hasattr(value, "tolist") and not isinstance(value, str):
        items = value.tolist()
        if isinstance(items, list):
            return [str(item) for item in items if str(item)]
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(";") if part.strip()]
    return []


def _meta(gazetteer: Gazetteer, entity: str) -> tuple[str | None, str | None]:
    entry: GazetteerEntry | None = gazetteer.by_name(entity)
    if entry is None:
        return None, None
    return entry.type, entry.parent


def _explode_entities(df: pd.DataFrame, gazetteer: Gazetteer) -> pd.DataFrame:
    if df.empty or "entities" not in df:
        return pd.DataFrame()
    result = df.copy()
    parsed = [_parse_entities(value) for value in result["entities"].tolist()]
    result["entity"] = pd.Series(parsed, index=result.index, dtype="object")
    result = result.explode("entity")
    result = result.dropna(subset=["entity"])
    result = result[result["entity"].astype(str).str.len() > 0]
    if result.empty:
        return result
    meta = result["entity"].map(lambda name: _meta(gazetteer, str(name)))
    result["type"] = meta.map(lambda item: item[0])
    result["parent"] = meta.map(lambda item: item[1])
    return result


def entity_frequency(df: pd.DataFrame, gazetteer: Gazetteer) -> pd.DataFrame:
    exploded = _explode_entities(df, gazetteer)
    if exploded.empty:
        return pd.DataFrame(columns=["entity", "type", "parent", "count", "share"])
    counts = exploded["entity"].value_counts().rename_axis("entity").reset_index(name="count")
    counts["share"] = counts["count"] / counts["count"].sum()
    counts["type"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[0])
    counts["parent"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[1])
    return counts[["entity", "type", "parent", "count", "share"]].sort_values(
        ["count", "entity"], ascending=[False, True]
    ).reset_index(drop=True)


def entity_by_group(df: pd.DataFrame, gazetteer: Gazetteer) -> pd.DataFrame:
    exploded = _explode_entities(df, gazetteer)
    if exploded.empty or "group" not in exploded:
        return pd.DataFrame(columns=["entity", "type", "parent", "group", "count", "share"])
    counts = exploded.groupby(["entity", "group"]).size().reset_index(name="count")
    totals = counts.groupby("entity")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    counts["type"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[0])
    counts["parent"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[1])
    return counts[["entity", "type", "parent", "group", "count", "share"]].sort_values(
        ["entity", "group"]
    ).reset_index(drop=True)


def entity_sentiment(df: pd.DataFrame, gazetteer: Gazetteer) -> pd.DataFrame:
    exploded = _explode_entities(df, gazetteer)
    if exploded.empty or "sentiment" not in exploded:
        return pd.DataFrame(columns=["entity", "type", "parent", "sentiment", "count", "share"])
    counts = exploded.groupby(["entity", "sentiment"]).size().reset_index(name="count")
    totals = counts.groupby("entity")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    counts["type"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[0])
    counts["parent"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[1])
    return counts[["entity", "type", "parent", "sentiment", "count", "share"]].sort_values(
        ["entity", "sentiment"]
    ).reset_index(drop=True)


def entity_topics(df: pd.DataFrame, gazetteer: Gazetteer) -> pd.DataFrame:
    exploded = _explode_entities(df, gazetteer)
    if exploded.empty or "topic_id" not in exploded:
        return pd.DataFrame(columns=["entity", "type", "parent", "topic_id", "count", "share"])
    counts = exploded.groupby(["entity", "topic_id"]).size().reset_index(name="count")
    totals = counts.groupby("entity")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    counts["type"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[0])
    counts["parent"] = counts["entity"].map(lambda name: _meta(gazetteer, str(name))[1])
    return counts[["entity", "type", "parent", "topic_id", "count", "share"]].sort_values(
        ["entity", "count"], ascending=[True, False]
    ).reset_index(drop=True)


def export_texts_by_entity(
    df: pd.DataFrame,
    gazetteer: Gazetteer,
    output_dir: Path,
    top_n: int = 10,
    samples: int = 50,
    random_state: int = 42,
) -> None:
    target = Path(output_dir) / "texts_by_entity"
    target.mkdir(parents=True, exist_ok=True)
    exploded = _explode_entities(df, gazetteer)
    if exploded.empty:
        return
    top_entities = entity_frequency(df, gazetteer).head(top_n)["entity"].tolist()
    for entity in top_entities:
        frame = exploded[exploded["entity"] == entity]
        sample_size = min(samples, len(frame))
        sampled = frame.sample(n=sample_size, random_state=random_state) if sample_size else frame
        columns = [
            column
            for column in ["entity", "type", "parent", "doc_id", "topic_id", "sentiment", "text"]
            if column in sampled
        ]
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(entity).strip().lower()).strip("_") or "entity"
        sampled[columns].to_csv(target / f"{safe_name}.csv", index=False, encoding="utf-8")
