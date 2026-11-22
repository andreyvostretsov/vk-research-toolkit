from pathlib import Path

import pandas as pd

from src.labels import add_label_column, classify_label, label_distribution
from src.profiles import LabelSet

MIGRATION = Path(__file__).parents[1] / "projects" / "migration_georgia"


def test_classify_visa():
    labels = LabelSet.from_yaml(MIGRATION / "labels.yaml")
    assert classify_label("Нужна виза и ВНЖ, документы", labels) == "visa/legal"


def test_classify_work():
    labels = LabelSet.from_yaml(MIGRATION / "labels.yaml")
    assert classify_label("Ищу работу, зарплата, удалёнка", labels) == "work/income"


def test_unknown_text_gets_default():
    labels = LabelSet.from_yaml(MIGRATION / "labels.yaml")
    assert classify_label("Сегодня я проспал", labels) == "unclear"


def test_add_label_column_uses_set_name():
    labels = LabelSet(
        name="topic",
        labels=("pets", "finance"),
        keywords={"pets": ("кошка", "собака"), "finance": ("кредит", "банк")},
        default="other",
    )
    frame = pd.DataFrame({"text": ["У меня кошка", "Взял кредит", "Просто текст"]})
    result = add_label_column(frame, labels)
    assert list(result["label_topic"]) == ["pets", "finance", "other"]


def test_label_distribution_has_shares():
    labels = LabelSet(
        name="topic",
        labels=("pets", "finance"),
        keywords={"pets": ("кошка",), "finance": ("кредит",)},
        default="other",
    )
    frame = pd.DataFrame({"text": ["кошка", "кошка", "кредит"]})
    result = label_distribution(add_label_column(frame, labels), labels)
    assert list(result.columns) == ["label", "count", "share"]
    assert result.loc[result["label"] == "pets", "share"].iloc[0] == 2 / 3
