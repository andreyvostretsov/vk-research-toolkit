from __future__ import annotations

import re

import pandas as pd

from .profiles import LabelSet


def _patterns(labelset: LabelSet) -> dict[str, tuple[re.Pattern[str], ...]]:
    return {
        label: tuple(
            re.compile(rf"(?<!\w){re.escape(keyword)}(?!\w)", re.IGNORECASE)
            for keyword in labelset.keywords.get(label, ())
        )
        for label in labelset.labels
    }


def classify_label(text: str, labelset: LabelSet) -> str:
    """Return the label with the most keyword hits, or the configured default."""
    value = "" if text is None else str(text)
    best_label = labelset.default
    best_score = 0
    for label, patterns in _patterns(labelset).items():
        score = sum(1 for pattern in patterns if pattern.search(value))
        if score > best_score:
            best_label = label
            best_score = score
    return best_label


def add_label_column(
    df: pd.DataFrame,
    labelset: LabelSet,
    text_column: str = "text",
) -> pd.DataFrame:
    result = df.copy()
    column = f"label_{labelset.name}"
    result[column] = result[text_column].map(lambda value: classify_label(value, labelset))
    return result


def label_distribution(df: pd.DataFrame, labelset: LabelSet) -> pd.DataFrame:
    column = f"label_{labelset.name}"
    if df.empty or column not in df:
        return pd.DataFrame(columns=["label", "count", "share"])
    order = list(dict.fromkeys([*labelset.labels, labelset.default]))
    counts = df[column].value_counts().reindex(order, fill_value=0).rename_axis("label").reset_index(name="count")
    total = counts["count"].sum()
    counts["share"] = counts["count"] / total if total else 0.0
    return counts


def label_temporal(df: pd.DataFrame, labelset: LabelSet) -> pd.DataFrame:
    column = f"label_{labelset.name}"
    if df.empty or column not in df or "period" not in df:
        return pd.DataFrame(columns=["period", "label", "count", "share"])
    counts = df.groupby(["period", column]).size().reset_index(name="count")
    counts = counts.rename(columns={column: "label"})
    totals = counts.groupby("period")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return counts.sort_values(["period", "label"]).reset_index(drop=True)


def label_by_group(df: pd.DataFrame, labelset: LabelSet) -> pd.DataFrame:
    column = f"label_{labelset.name}"
    if df.empty or column not in df or "group" not in df:
        return pd.DataFrame(columns=["group", "label", "count", "share"])
    counts = df.groupby(["group", column]).size().reset_index(name="count")
    counts = counts.rename(columns={column: "label"})
    totals = counts.groupby("group")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return counts.sort_values(["group", "label"]).reset_index(drop=True)
