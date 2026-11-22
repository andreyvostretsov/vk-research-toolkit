import numpy as np

from src.metrics import topic_stability


def test_topic_stability_empty_is_zero():
    result = topic_stability(np.empty((0, 0)), np.array([]), n_topics=2, random_state=42)
    assert result["score"] == 0.0
