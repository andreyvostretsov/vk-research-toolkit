from __future__ import annotations

from typing import Any, Callable

import pandas as pd

from .gazetteer import (
    entity_by_group,
    entity_frequency,
    entity_sentiment,
    entity_topics,
)
from .labels import (
    label_by_group,
    label_distribution,
    label_temporal,
)
from .profiles import ProfileError


def _empty(*columns: str) -> pd.DataFrame:
    return pd.DataFrame(columns=list(columns))


def topic_distribution(df: pd.DataFrame, profile: Any = None) -> pd.DataFrame:
    if df.empty or "topic_id" not in df:
        return _empty("topic_id", "count", "share")
    counts = df["topic_id"].value_counts().sort_index().rename_axis("topic_id").reset_index(name="count")
    counts["share"] = counts["count"] / counts["count"].sum()
    return counts


def temporal_dynamics(df: pd.DataFrame, profile: Any = None) -> pd.DataFrame:
    if df.empty or "period" not in df or "topic_id" not in df:
        return _empty("period", "topic_id", "count", "share")
    counts = df.groupby(["period", "topic_id"]).size().reset_index(name="count")
    totals = counts.groupby("period")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return counts.sort_values(["period", "topic_id"]).reset_index(drop=True)


def group_comparison(df: pd.DataFrame, profile: Any = None) -> pd.DataFrame:
    if df.empty or "group" not in df or "topic_id" not in df:
        return _empty("group", "topic_id", "count", "share")
    counts = df.groupby(["group", "topic_id"]).size().reset_index(name="count")
    totals = counts.groupby("group")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return counts.sort_values(["group", "topic_id"]).reset_index(drop=True)


def labels_distribution(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.labels is None:
        return _empty("label", "count", "share")
    return label_distribution(df, profile.labels)


def labels_temporal(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.labels is None:
        return _empty("period", "label", "count", "share")
    return label_temporal(df, profile.labels)


def labels_by_group(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.labels is None:
        return _empty("group", "label", "count", "share")
    return label_by_group(df, profile.labels)


def entities_frequency(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.gazetteer is None:
        return _empty("entity", "type", "parent", "count", "share")
    return entity_frequency(df, profile.gazetteer)


def entities_by_group(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.gazetteer is None:
        return _empty("entity", "type", "parent", "group", "count", "share")
    return entity_by_group(df, profile.gazetteer)


def entities_sentiment(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.gazetteer is None:
        return _empty("entity", "type", "parent", "sentiment", "count", "share")
    return entity_sentiment(df, profile.gazetteer)


def entities_topics(df: pd.DataFrame, profile: Any) -> pd.DataFrame:
    if profile.gazetteer is None:
        return _empty("entity", "type", "parent", "topic_id", "count", "share")
    return entity_topics(df, profile.gazetteer)


ANALYSES: dict[str, Callable[[pd.DataFrame, Any], pd.DataFrame]] = {
    "topic_distribution": topic_distribution,
    "temporal_dynamics": temporal_dynamics,
    "group_comparison": group_comparison,
    "label_distribution": labels_distribution,
    "label_temporal": labels_temporal,
    "label_by_group": labels_by_group,
    "entity_frequency": entities_frequency,
    "entity_by_group": entities_by_group,
    "entity_sentiment": entities_sentiment,
    "entity_topics": entities_topics,
}

KNOWN_ANALYSES = frozenset(ANALYSES)


def _output_key(name: str, profile: Any) -> str:
    if name in {"label_distribution", "label_temporal", "label_by_group"}:
        if profile.labels is None:
            return name
        suffix = name.removeprefix("label_")
        return f"label_{profile.labels.name}_{suffix}"
    return name


def compute_analysis(df: pd.DataFrame, profile: Any) -> dict[str, pd.DataFrame]:
    results: dict[str, pd.DataFrame] = {}
    for name in profile.analysis:
        if name not in ANALYSES:
            raise ProfileError(f"unknown analysis: {name}")
        results[_output_key(name, profile)] = ANALYSES[name](df, profile)
    return results
