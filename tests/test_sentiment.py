import pandas as pd

from src.profiles import SentimentLexicon
from src.sentiment import add_sentiment_column, classify_sentiment


def test_custom_lexicon_changes_labels():
    lexicon = SentimentLexicon(positive=frozenset({"класс"}), negative=frozenset({"ужасно"}))
    assert classify_sentiment("Это просто класс", lexicon) == "positive"
    assert classify_sentiment("Всё ужасно", lexicon) == "negative"
    assert classify_sentiment("Обычный день", lexicon) == "neutral"


def test_mapping_lexicon_is_accepted():
    frame = pd.DataFrame({"text": ["класс", "ужас"]})
    result = add_sentiment_column(
        frame, {"positive": ["класс"], "negative": ["ужас"]}
    )
    assert list(result["sentiment"]) == ["positive", "negative"]
