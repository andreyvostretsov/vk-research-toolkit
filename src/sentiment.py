from __future__ import annotations

from typing import Any, Literal

from .profiles import SentimentLexicon

Sentiment = Literal["positive", "negative", "neutral"]

POSITIVE_WORDS = {
    "good",
    "great",
    "thanks",
    "thank",
    "ok",
    "yes",
    "хорошо",
    "спасибо",
    "супер",
    "отлично",
    "да",
    "норм",
}
NEGATIVE_WORDS = {
    "bad",
    "problem",
    "no",
    "not",
    "нет",
    "плохо",
    "проблема",
    "сложно",
    "дорого",
    "отказ",
    "штраф",
}

DEFAULT_LEXICON = SentimentLexicon(
    positive=frozenset(POSITIVE_WORDS),
    negative=frozenset(NEGATIVE_WORDS),
)


def classify_sentiment(
    text: str,
    lexicon: SentimentLexicon | None = None,
) -> Sentiment:
    active = lexicon or DEFAULT_LEXICON
    tokens = {token.strip(".,!?;:()[]{}\"'").lower() for token in str(text).split()}
    positive = len(tokens & active.positive)
    negative = len(tokens & active.negative)
    if positive > negative:
        return "positive"
    if negative > positive:
        return "negative"
    return "neutral"


def _as_lexicon(value: Any) -> SentimentLexicon:
    if isinstance(value, SentimentLexicon):
        return value
    if isinstance(value, dict) and ("positive" in value or "negative" in value):
        return SentimentLexicon(
            positive=frozenset(str(word) for word in value.get("positive", [])),
            negative=frozenset(str(word) for word in value.get("negative", [])),
        )
    return DEFAULT_LEXICON


def add_sentiment_column(
    df,
    lexicon: SentimentLexicon | dict[str, Any] | None = None,
    text_column: str = "text",
):
    active = _as_lexicon(lexicon)
    result = df.copy()
    result["sentiment"] = result[text_column].map(
        lambda value: classify_sentiment(value, active)
    )
    return result
