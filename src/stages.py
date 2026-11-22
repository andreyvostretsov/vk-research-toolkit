from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

import pandas as pd

from .gazetteer import add_entities_column
from .labels import add_label_column
from .profiles import ProfileError
from .sentiment import add_sentiment_column
from .topics import assign_topics

Stage = Callable[[pd.DataFrame, "StageContext"], pd.DataFrame]


@dataclass
class StageContext:
    profile: Any | None
    embeddings: Any | None
    random_state: int = 42


def _stage_topics(df: pd.DataFrame, context: StageContext) -> pd.DataFrame:
    if context.embeddings is None:
        raise ProfileError("topics stage requires embeddings")
    n_topics = 10
    if context.profile is not None:
        n_topics = int(context.profile.runtime.get("n_topics", 10))
    return assign_topics(context.embeddings, df, n_topics, context.random_state)


def _stage_sentiment(df: pd.DataFrame, context: StageContext) -> pd.DataFrame:
    lexicon = context.profile.sentiment if context.profile is not None else None
    return add_sentiment_column(df, lexicon)


def _stage_labels(df: pd.DataFrame, context: StageContext) -> pd.DataFrame:
    if context.profile is None or context.profile.labels is None:
        raise ProfileError("labels stage requires a labels profile")
    return add_label_column(df, context.profile.labels)


def _stage_entities(df: pd.DataFrame, context: StageContext) -> pd.DataFrame:
    if context.profile is None or context.profile.gazetteer is None:
        raise ProfileError("entities stage requires a gazetteer profile")
    return add_entities_column(df, context.profile.gazetteer)


KNOWN_STAGES: dict[str, Stage] = {
    "topics": _stage_topics,
    "sentiment": _stage_sentiment,
    "labels": _stage_labels,
    "entities": _stage_entities,
}


def run_stages(
    df: pd.DataFrame,
    names: list[str],
    context: StageContext,
    registry: Mapping[str, Stage] | None = None,
) -> pd.DataFrame:
    stages = registry if registry is not None else KNOWN_STAGES
    result = df
    for name in names:
        stage = stages.get(name)
        if stage is None:
            raise ProfileError(f"unknown enrichment stage: {name}")
        result = stage(result, context)
    return result
