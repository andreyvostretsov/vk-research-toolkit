from __future__ import annotations

import json

import pandas as pd


def aggregate_messages(df: pd.DataFrame, time_window: str, mode: str = "window") -> pd.DataFrame:
    """Aggregate cleaned messages into analysis documents.

    ``mode="window"`` joins messages by source/group/time window (the original
    chat-level baseline). ``mode="message"`` keeps one row per message, which is
    better for author-level, place-level, and stance analysis.
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "doc_id",
                "group",
                "source",
                "window_start",
                "window_end",
                "period",
                "text",
                "message_count",
                "lang_distribution",
            ]
        )

    work = df.sort_values("datetime").copy()
    if "source" not in work:
        work["source"] = "unknown"
    if "lang" not in work:
        work["lang"] = "other"

    if mode == "message":
        return _message_level(work)

    grouped = work.groupby(["source", "group", pd.Grouper(key="datetime", freq=time_window)])
    docs = grouped.agg(
        text=("clean_text", lambda values: "\n".join(values.astype(str))),
        message_count=("clean_text", "size"),
        period=("period", "first"),
        lang_distribution=("lang", _lang_distribution),
    ).reset_index()
    docs = docs.rename(columns={"datetime": "window_start"})
    docs["window_end"] = docs["window_start"] + pd.to_timedelta(time_window)
    docs = docs[docs["message_count"] > 0].reset_index(drop=True)
    docs.insert(0, "doc_id", docs.index.map(lambda idx: f"doc_{idx:08d}"))
    return docs[
        [
            "doc_id",
            "group",
            "source",
            "window_start",
            "window_end",
            "period",
            "text",
            "message_count",
            "lang_distribution",
        ]
    ]


def _message_level(work: pd.DataFrame) -> pd.DataFrame:
    docs = work.reset_index(drop=True).copy()
    docs.insert(0, "doc_id", docs.index.map(lambda idx: f"msg_{idx:08d}"))
    docs["window_start"] = docs["datetime"]
    docs["window_end"] = docs["datetime"]
    docs["text"] = docs["clean_text"].astype(str)
    docs["message_count"] = 1
    docs["lang_distribution"] = docs["lang"].map(
        lambda value: json.dumps({str(value): 1.0}, ensure_ascii=False)
    )
    columns = [
        "doc_id",
        "group",
        "source",
        "window_start",
        "window_end",
        "period",
        "text",
        "message_count",
        "lang_distribution",
    ]
    if "author_hash" in docs:
        columns.append("author_hash")
    return docs[columns].reset_index(drop=True)


def _lang_distribution(values: pd.Series) -> str:
    counts = values.value_counts(normalize=True).round(4).to_dict()
    return json.dumps(counts, ensure_ascii=False, sort_keys=True)
