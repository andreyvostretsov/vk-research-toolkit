# Topic-Agnostic VK Research MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Сделать CLI-приложение, в котором тема исследования задаётся `project.yaml`, а не правкой Python-кода.

**Architecture:** Доменные словари выносятся в типизированные профили (`RelevanceProfile`, `LabelSet`, `Gazetteer`, `SentimentLexicon`). `ProjectProfile` собирает их и пути проекта. Этапы и анализы регистрируются по имени и включаются списками в YAML. VK остаётся единственным источником; входной CSV сохраняет текущий контракт.

**Tech Stack:** Python 3.11, pandas, PyYAML, scikit-learn, pytest, `requests`.

**Spec:** `docs/superpowers/specs/2026-11-22-topic-agnostic-mvp-design.md`

## Global Constraints

- Python 3.11, существующее `.venv`; новые зависимости не добавлять.
- Входной CSV в MVP остаётся с колонками `datetime, author, group, comment`.
- Все пути в `project.yaml` разрешаются относительно каталога проекта.
- Пользовательские сообщения об ошибках — на русском; идентификаторы кода — на английском.
- Тесты не ходят в сеть.
- После каждого задания `pytest -q` зелёный.
- Коммит после каждого задания, сообщение в стиле `feat: ...` или `refactor: ...`.

## Review Focus

- Путь в `project.yaml` указывает на отсутствующий YAML: `ProfileError` с именем файла, код выхода 2, ни одного сетевого запроса.
- `labels` или `gazetteer` не заданы, соответствующий этап выключен: пайплайн работает и не создаёт лишних колонок; если этап включён — понятная ошибка.
- Пустой входной CSV: пустые таблицы, нулевые метрики, код выхода 0.
- Текст без совпадений по словарю: метка `default` или пустой список сущностей, без исключения.
- `discover`: дубликаты `group_id` схлопываются, одна упавшая группа не прерывает остальные.

---

### Task 1: Profile value objects and YAML loaders

**Files:**
- Create: `src/profiles.py`
- Create: `tests/test_profiles.py`
- Create: `tests/fixtures/profiles/relevance.yaml`
- Create: `tests/fixtures/profiles/labels.yaml`
- Create: `tests/fixtures/profiles/gazetteer.yaml`
- Create: `tests/fixtures/profiles/sentiment.yaml`

**Interfaces:**
- Produces: `ProfileError`, `WeightedTerm(term: str, weight: int)`, `WrongPlaceMarker(term: str, unless_any: tuple[str, ...])`, `RelevanceProfile`, `LabelSet`, `GazetteerEntry`, `Gazetteer`, `SentimentLexicon`; each profile class has `from_yaml(path: Path) -> Self`.
- `RelevanceProfile` fields: `include_terms`, `exclude_terms`, `geo_stems`, `geo_query_terms`, `category_penalties`, `soft_penalties`, `wrong_place_markers`, `geo_name_bonus`, `geo_text_bonus`, `no_geo_penalty`, `no_geo_penalty_with_include`, `query_name_bonus`, `query_text_bonus`, `query_token_name_bonus`, `query_token_text_bonus`, `min_score`.
- `LabelSet` fields: `name`, `labels`, `keywords`, `default`.
- `Gazetteer` fields: `entries`; method `by_name(name: str) -> GazetteerEntry | None`.
- `SentimentLexicon` fields: `positive`, `negative`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_profiles.py
from pathlib import Path

import pytest

from src.profiles import (
    Gazetteer,
    LabelSet,
    ProfileError,
    RelevanceProfile,
    SentimentLexicon,
)

FIXTURES = Path(__file__).parent / "fixtures" / "profiles"


def test_load_relevance_profile():
    profile = RelevanceProfile.from_yaml(FIXTURES / "relevance.yaml")
    assert [term.term for term in profile.include_terms] == ["переезд", "работа"]
    assert profile.exclude_terms == ("ресторан",)
    assert profile.geo_stems == ("берлин",)
    assert profile.wrong_place_markers[0].term == "тбилисск"
    assert profile.min_score == 25


def test_load_labelset():
    labels = LabelSet.from_yaml(FIXTURES / "labels.yaml")
    assert labels.name == "topic"
    assert labels.labels == ("pets", "finance")
    assert labels.keywords["pets"] == ("кошка", "собака")
    assert labels.default == "other"


def test_load_gazetteer():
    gazetteer = Gazetteer.from_yaml(FIXTURES / "gazetteer.yaml")
    entry = gazetteer.by_name("Berlin")
    assert entry is not None
    assert "берлин" in entry.aliases
    assert entry.type == "city"


def test_load_sentiment():
    lexicon = SentimentLexicon.from_yaml(FIXTURES / "sentiment.yaml")
    assert "класс" in lexicon.positive
    assert "ужасно" in lexicon.negative


def test_missing_file_raises_profile_error():
    with pytest.raises(ProfileError, match="not found"):
        LabelSet.from_yaml(FIXTURES / "missing.yaml")


def test_unknown_default_label_raises(tmp_path):
    path = tmp_path / "labels.yaml"
    path.write_text(
        "name: topic\ndefault: missing\nlabels:\n  pets: [кошка]\n",
        encoding="utf-8",
    )
    with pytest.raises(ProfileError, match="default"):
        LabelSet.from_yaml(path)
```

Fixtures:

```yaml
# tests/fixtures/profiles/relevance.yaml
include:
  - [переезд, 15]
  - [работа, 5]
exclude: [ресторан]
geo_stems: [берлин]
geo_query_terms: [берлин]
category_penalties:
  - [ресторан, 25]
soft_penalties:
  - [туризм, 10]
wrong_place_markers:
  - term: тбилисск
    unless_any: [грузи]
geo_name_bonus: 25
geo_text_bonus: 15
no_geo_penalty: 25
no_geo_penalty_with_include: 10
query_name_bonus: 25
query_text_bonus: 10
query_token_name_bonus: 6
query_token_text_bonus: 2
min_score: 25
```

```yaml
# tests/fixtures/profiles/labels.yaml
name: topic
default: other
labels:
  pets: [кошка, собака]
  finance: [кредит, банк]
```

```yaml
# tests/fixtures/profiles/gazetteer.yaml
entities:
  Berlin:
    type: city
    parent: null
    aliases: [berlin, берлин]
```

```yaml
# tests/fixtures/profiles/sentiment.yaml
positive: [класс, спасибо]
negative: [ужасно, проблема]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_profiles.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.profiles'`.

- [ ] **Step 3: Implement `src/profiles.py`**

Use frozen dataclasses. `from_yaml` reads UTF-8 YAML, raises `ProfileError(f"{path}: not found")` when the file is absent, and `ProfileError` with a field-specific message for malformed values. Parse `include`/`category_penalties`/`soft_penalties` as two-item lists into `WeightedTerm`. Default `min_score` to `25` and bonuses to the values shown in the fixture. `Gazetteer.by_name` is a dictionary lookup built in `__post_init__` or a property.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_profiles.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/profiles.py tests/test_profiles.py tests/fixtures/profiles
git commit -m "feat: add typed research profiles"
```

---

### Task 2: Migration profile data

**Files:**
- Create: `projects/migration_georgia/relevance.yaml`
- Create: `projects/migration_georgia/labels.yaml`
- Create: `projects/migration_georgia/gazetteer.yaml`
- Create: `projects/migration_georgia/sentiment.yaml`
- Create: `projects/migration_georgia/queries.txt`
- Create: `tests/test_migration_profile.py`

**Interfaces:**
- Consumes: `RelevanceProfile`, `LabelSet`, `Gazetteer`, `SentimentLexicon` from Task 1.
- Produces: migration YAML files used by Tasks 3–6 and 11.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_migration_profile.py
from pathlib import Path

from src.profiles import Gazetteer, LabelSet, RelevanceProfile, SentimentLexicon

PROJECT = Path(__file__).parents[1] / "projects" / "migration_georgia"


def test_migration_labelset_matches_old_taxonomy():
    labels = LabelSet.from_yaml(PROJECT / "labels.yaml")
    assert labels.name == "driver"
    assert len(labels.labels) == 11
    assert labels.default == "unclear"
    assert "внж" in labels.keywords["visa/legal"]


def test_migration_gazetteer_has_tbilisi():
    gazetteer = Gazetteer.from_yaml(PROJECT / "gazetteer.yaml")
    entry = gazetteer.by_name("Tbilisi")
    assert entry is not None
    assert "тбилиси" in entry.aliases
    assert len(gazetteer.entries) >= 50


def test_migration_relevance_has_exclusions():
    profile = RelevanceProfile.from_yaml(PROJECT / "relevance.yaml")
    assert "ресторан" in profile.exclude_terms
    assert "тбилис" in profile.geo_stems


def test_migration_sentiment_has_russian_words():
    lexicon = SentimentLexicon.from_yaml(PROJECT / "sentiment.yaml")
    assert "спасибо" in lexicon.positive
    assert "проблема" in lexicon.negative


def test_queries_file_has_15_queries():
    lines = [
        line.strip()
        for line in (PROJECT / "queries.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert len(lines) == 15
    assert "ВНЖ Грузия" in lines
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_migration_profile.py -q`
Expected: FAIL with `ProfileError: ... not found`.

- [ ] **Step 3: Create the profile files**

Copy values verbatim from the current code:

- `labels.yaml`: `name: driver`, `default: unclear`, labels and keywords from `DRIVER_CATEGORIES` and `_KEYWORDS` in `src/migration_drivers.py`.
- `gazetteer.yaml`: `entities:` from `GEORGIA_TOPONYMS` and `TOPONYM_META` in `src/toponyms.py`; each entry gets `type`, `parent`, `aliases`.
- `relevance.yaml`: `include` from `POSITIVE`, `exclude` from `HARD_EXCLUDE_NAME`, `geo_stems` from `GEO_STEMS`, `geo_query_terms` from `GEO_QUERY_WORDS`, `category_penalties` from `CATEGORY_NEGATIVE`, `soft_penalties` from `SOFT_NEGATIVE`, `wrong_place_markers` with `term: тбилисск` and `unless_any: [грузи]`.
- `sentiment.yaml`: `POSITIVE_WORDS` and `NEGATIVE_WORDS` from `src/sentiment.py`.
- `queries.txt`: copy the 15 non-comment lines from `configs/search_queries.txt`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_migration_profile.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add projects/migration_georgia tests/test_migration_profile.py
git commit -m "feat: add migration research profile"
```

---

### Task 3: Relevance scoring from profile

**Files:**
- Modify: `src/group_relevance.py`
- Modify: `tests/test_group_relevance.py`
- Modify: `scripts/search_vk_groups.py`

**Interfaces:**
- Consumes: `RelevanceProfile`, `WrongPlaceMarker` from Task 1.
- Produces: `score_relevance(name, category, description, query, profile: RelevanceProfile) -> RelevanceResult`; `prefilter` and `inspect_candidate` accept `relevance_profile`.

- [ ] **Step 1: Write the failing tests**

Replace `tests/test_group_relevance.py` with:

```python
from pathlib import Path

import pytest

from src.group_relevance import score_relevance
from src.profiles import RelevanceProfile

MIGRATION = Path(__file__).parents[1] / "projects" / "migration_georgia"


@pytest.fixture(scope="module")
def profile():
    return RelevanceProfile.from_yaml(MIGRATION / "relevance.yaml")


def test_migration_discussion_is_relevant(profile):
    result = score_relevance(
        "Подслушано Тбилиси",
        "Общение",
        "Здесь можно задать вопрос, получить совет и помочь другим.",
        "вопросы",
        profile,
    )
    assert result.score >= 40
    assert not result.excluded


def test_restaurant_is_excluded(profile):
    result = score_relevance(
        "Грузинский ресторан Тбилиси", "Кафе, ресторан", "Кухня и доставка", "Тбилиси", profile
    )
    assert result.excluded
    assert result.score == 0


def test_tourism_is_below_recommendation_threshold(profile):
    result = score_relevance(
        "Грузия Тбилиси", "Туризм, путешествия", "Культура, кухня, традиции", "Тбилиси", profile
    )
    assert result.score < 30


def test_generic_sports_group_is_not_relevant(profile):
    result = score_relevance("ФК Динамо Тбилиси", "Футбол", "Футбольный клуб", "Тбилиси", profile)
    assert result.score < 25


def test_krasnodar_stanitsa_is_excluded(profile):
    result = score_relevance(
        "Подслушано Тбилисская", "Новости", "Станица Тбилисская, Краснодарский край", "Тбилиси", profile
    )
    assert result.excluded


def test_custom_profile_has_its_own_exclusions(tmp_path):
    path = tmp_path / "relevance.yaml"
    path.write_text(
        "include: [[рыбалка, 10]]\n"
        "exclude: [рыбалка]\n"
        "geo_stems: []\n"
        "geo_query_terms: []\n"
        "category_penalties: []\n"
        "soft_penalties: []\n"
        "wrong_place_markers: []\n",
        encoding="utf-8",
    )
    custom = RelevanceProfile.from_yaml(path)
    result = score_relevance("Клуб рыбалки", "Хобби", "", "рыбалка", custom)
    assert result.excluded
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_group_relevance.py -q`
Expected: FAIL with `TypeError: score_relevance() takes 4 positional arguments but 5 were given`.

- [ ] **Step 3: Refactor `src/group_relevance.py` and its callers**

Remove module constants `GEO_STEMS`, `GEO_QUERY_WORDS`, `HARD_EXCLUDE_NAME`, `SOFT_NEGATIVE`, `POSITIVE`, `CATEGORY_NEGATIVE`. Keep `normalize`, `_tokens`, `_variants`, `_has_any`, `RelevanceResult`. Implement the existing scoring sequence using `profile` fields. Replace the hardcoded `тбилисск` check with:

```python
for marker in profile.wrong_place_markers:
    if marker.term in name_n and not any(stem in name_n for stem in marker.unless_any):
        return RelevanceResult(0, True, "не тот населённый пункт", ["не тот город"])
```

In `scripts/search_vk_groups.py`, add `--relevance-profile` with default `projects/migration_georgia/relevance.yaml`, load the profile once in `main`, and pass it through `prefilter` and `inspect_candidate`. If `--min-relevance` is not passed, use `profile.min_score`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_group_relevance.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/group_relevance.py tests/test_group_relevance.py scripts/search_vk_groups.py
git commit -m "refactor: drive relevance scoring from profile"
```

---

### Task 4: Generic lexicon labels

**Files:**
- Create: `src/labels.py`
- Create: `tests/test_labels.py`

**Interfaces:**
- Consumes: `LabelSet` from Task 1.
- Produces: `classify_label(text, labelset) -> str`; `add_label_column(df, labelset, text_column="text")` adds `label_<name>`; `label_distribution`, `label_temporal`, `label_by_group`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_labels.py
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
    assert classify_label("Сегодня хорошая погода", labels) == "unclear"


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_labels.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.labels'`.

- [ ] **Step 3: Implement `src/labels.py`**

Port the scoring loop from `classify_migration_driver`: count keyword matches with `(?<!\w)term(?!\w)` and `re.IGNORECASE`, choose the highest count, return `labelset.default` on zero. `label_temporal` groups by `period`, `label`; `label_by_group` groups by `group`, `label`; both return `count` and `share`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_labels.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/labels.py tests/test_labels.py
git commit -m "feat: add generic lexicon labeler"
```

---

### Task 5: Generic gazetteer and entity analyses

**Files:**
- Create: `src/gazetteer.py`
- Create: `tests/test_gazetteer.py`

**Interfaces:**
- Consumes: `Gazetteer`, `GazetteerEntry` from Task 1.
- Produces: `extract_entities(text, gazetteer) -> list[str]`; `add_entities_column(df, gazetteer, text_column="text")` adds `entities`; `entity_frequency`, `entity_by_group`, `entity_sentiment`, `entity_topics`; `export_texts_by_entity`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_gazetteer.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_gazetteer.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.gazetteer'`.

- [ ] **Step 3: Implement `src/gazetteer.py`**

Port `_normalize_text`, `_CYRILLIC_VOWELS`, `_alias_pattern`, `_parse` from `src/toponyms.py`, replacing the global dictionaries with `gazetteer.entries`. `entity_frequency` returns `entity`, `type`, `parent`, `count`, `share`; `entity_by_group` adds `group`; `entity_sentiment` adds `sentiment`; `entity_topics` adds `topic_id`. `export_texts_by_entity(df, gazetteer, output_dir, top_n=10, samples=50, random_state=42)` writes one CSV per entity into `texts_by_entity/`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_gazetteer.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/gazetteer.py tests/test_gazetteer.py
git commit -m "feat: add configurable gazetteer"
```

---

### Task 6: Configurable sentiment lexicon

**Files:**
- Modify: `src/sentiment.py`
- Create: `tests/test_sentiment.py`

**Interfaces:**
- Consumes: `SentimentLexicon` from Task 1.
- Produces: `classify_sentiment(text, lexicon: SentimentLexicon | None = None) -> str`; `add_sentiment_column(df, lexicon=None, text_column="text")`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_sentiment.py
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sentiment.py -q`
Expected: FAIL with `TypeError: classify_sentiment() takes 1 positional argument but 2 were given`.

- [ ] **Step 3: Refactor `src/sentiment.py`**

Keep a `DEFAULT_LEXICON` built from the current `POSITIVE_WORDS` and `NEGATIVE_WORDS`. `add_sentiment_column` accepts `SentimentLexicon`, a mapping with `positive`/`negative` keys, or `None`; a mapping is converted to `SentimentLexicon`. The current `config.sentiment` mapping has no word lists, so it falls back to `DEFAULT_LEXICON`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sentiment.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/sentiment.py tests/test_sentiment.py
git commit -m "refactor: make sentiment lexicon configurable"
```

---

### Task 7: ProjectProfile and stage registry

**Files:**
- Create: `src/project.py`
- Create: `src/stages.py`
- Create: `tests/test_project.py`
- Create: `tests/test_stages.py`
- Create: `tests/fixtures/project_minimal/project.yaml`
- Create: `tests/fixtures/project_minimal/relevance.yaml`
- Create: `tests/fixtures/project_minimal/labels.yaml`
- Create: `tests/fixtures/project_minimal/gazetteer.yaml`
- Create: `tests/fixtures/project_minimal/sentiment.yaml`
- Create: `tests/fixtures/project_minimal/input.csv`

**Interfaces:**
- Consumes: all four profiles, `ProfileError`.
- Produces: `ProjectProfile` (fields in spec) with `from_yaml`; `StageContext(profile, embeddings, random_state)`; `KNOWN_STAGES`; `run_stages(df, names, context, registry=None)`.
- `relevance`, `labels`, `gazetteer`, `sentiment` are optional (`None` when the key is absent). `ProjectProfile.from_yaml` validates `enrichment` against `KNOWN_STAGES`, requires `labels`/`gazetteer` when those stages are enabled, and requires `topics` in MVP. `discover` later requires `relevance`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_project.py
import shutil
from pathlib import Path

import pytest

from src.profiles import ProfileError
from src.project import ProjectProfile

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def copy_project(tmp_path: Path) -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURE, target)
    return target


def test_paths_resolve_relative_to_project(tmp_path):
    root = copy_project(tmp_path)
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    assert profile.name == "minimal"
    assert profile.input_csv == root / "input.csv"
    assert profile.output_dir == root / "output"
    assert profile.raw_dir == root / "raw"


def test_unknown_enrichment_raises(tmp_path):
    root = copy_project(tmp_path)
    text = (root / "project.yaml").read_text(encoding="utf-8")
    (root / "project.yaml").write_text(
        text.replace("enrichment: [topics, sentiment, labels, entities]",
                     "enrichment: [topics, magic]"),
        encoding="utf-8",
    )
    with pytest.raises(ProfileError, match="magic"):
        ProjectProfile.from_yaml(root / "project.yaml")


def test_enabled_labels_without_file_raises(tmp_path):
    root = copy_project(tmp_path)
    (root / "labels.yaml").unlink()
    with pytest.raises(ProfileError, match="labels"):
        ProjectProfile.from_yaml(root / "project.yaml")
```

```python
# tests/test_stages.py
import pandas as pd

from src.stages import StageContext, run_stages


def test_stages_run_in_requested_order():
    calls = []

    def first(frame, context):
        calls.append("first")
        frame = frame.copy()
        frame["first"] = 1
        return frame

    def second(frame, context):
        calls.append("second")
        frame = frame.copy()
        frame["second"] = 2
        return frame

    context = StageContext(profile=None, embeddings=None, random_state=42)
    result = run_stages(
        pd.DataFrame({"text": ["x"]}),
        ["second", "first"],
        context,
        registry={"first": first, "second": second},
    )
    assert calls == ["second", "first"]
    assert list(result.columns) == ["text", "second", "first"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_project.py tests/test_stages.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.project'`.

- [ ] **Step 3: Implement `src/project.py` and `src/stages.py`**

`ProjectProfile.from_yaml` loads YAML, resolves paths, loads referenced profiles, and validates. `to_dict()` returns a JSON-serializable mapping with string paths. `stages.py` defines `StageContext`, `KNOWN_STAGES` with names `topics`, `sentiment`, `labels`, `entities`, and `run_stages`; unknown name raises `ProfileError`. Register the real stage functions here, importing `src.topics`, `src.sentiment`, `src.labels`, `src.gazetteer`.

Fixture `project.yaml`:

```yaml
name: minimal
timezone: UTC
languages: [ru, en]
city: null
city_id: null
queries: [тест]
groups: []
input_csv: input.csv
output_dir: output
raw_dir: raw
reports_dir: reports
relevance: relevance.yaml
labels: labels.yaml
gazetteer: gazetteer.yaml
sentiment: sentiment.yaml
enrichment: [topics, sentiment, labels, entities]
analysis: [topic_distribution, label_distribution, entity_frequency]
runtime:
  aggregation_mode: message
  min_text_length: 2
  n_topics: 2
  embedding_backend: tfidf
  random_state: 42
  anonymization_salt: test
  save_interim_parquet: false
  make_plots: false
```

`input.csv` is a header plus three rows; texts mention `Берлин`, `кошка` and `кредит`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_project.py tests/test_stages.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/project.py src/stages.py tests/test_project.py tests/test_stages.py tests/fixtures/project_minimal
git commit -m "feat: add project profile and stage registry"
```

---

### Task 8: Analysis registry and topic-agnostic pipeline

**Files:**
- Modify: `src/analysis.py`
- Modify: `src/pipeline.py`
- Modify: `src/export.py`
- Modify: `src/metrics.py`
- Modify: `src/config.py`
- Modify: `run_pipeline.py`
- Modify: `tests/test_pipeline_smoke.py`
- Create: `tests/test_pipeline_topic_agnostic.py`

**Interfaces:**
- Consumes: `ProjectProfile`, `run_stages`, `label_*`, `entity_*`.
- Produces: `run_pipeline(profile: ProjectProfile) -> dict`; `compute_analysis(df, profile)`; `PipelineConfig.from_project(profile)`; analysis names from spec.
- `compute_analysis` returns keys that are also output filenames: `label_distribution` becomes `label_<labels.name>_distribution`, `label_temporal` becomes `label_<labels.name>_temporal`, `label_by_group` becomes `label_<labels.name>_by_group`; entity analyses keep their names.
- `topics` is required in `enrichment` for MVP; `ProjectProfile` raises `ProfileError` if missing.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_pipeline_topic_agnostic.py
import shutil
from pathlib import Path

from src.project import ProjectProfile
from src.pipeline import run_pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def test_pipeline_writes_generic_outputs(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(FIXTURE, root)
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    result = run_pipeline(profile)
    assert len(result["documents"]) == 3
    assert (root / "output" / "documents_enriched.csv").exists()
    assert (root / "output" / "label_topic_distribution.csv").exists()
    assert (root / "output" / "entity_frequency.csv").exists()
    assert (root / "output" / "metrics.json").exists()


def test_disabled_analysis_is_not_written(tmp_path):
    root = tmp_path / "project"
    shutil.copytree(FIXTURE, root)
    text = (root / "project.yaml").read_text(encoding="utf-8")
    (root / "project.yaml").write_text(
        text.replace(
            "analysis: [topic_distribution, label_distribution, entity_frequency]",
            "analysis: [topic_distribution]",
        ),
        encoding="utf-8",
    )
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    run_pipeline(profile)
    assert not (root / "output" / "label_topic_distribution.csv").exists()
```

Add to `tests/test_pipeline_smoke.py` (also add `import shutil` and the `ProjectProfile` import at the top):

```python
def test_empty_input_writes_empty_outputs(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(Path(__file__).parent / "fixtures" / "project_minimal", project)
    (project / "input.csv").write_text("datetime,author,group,comment\n", encoding="utf-8")
    profile = ProjectProfile.from_yaml(project / "project.yaml")
    run_pipeline(profile)
    assert (project / "output" / "metrics.json").exists()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_pipeline_topic_agnostic.py tests/test_pipeline_smoke.py -q`
Expected: FAIL with `TypeError` or `ModuleNotFoundError`.

- [ ] **Step 3: Refactor analysis, pipeline, export, metrics**

`analysis.py` keeps `topic_distribution`, `temporal_dynamics`, `group_comparison` and adds `label_distribution`, `label_temporal`, `label_by_group`, `entity_frequency`, `entity_by_group`, `entity_sentiment`, `entity_topics`. Each function returns an empty frame with the documented columns when its required column is absent. `compute_analysis` raises `ProfileError` for an unknown name and renames label keys:

```python
if name == "label_distribution":
    key = f"label_{profile.labels.name}_distribution"
elif name == "label_temporal":
    key = f"label_{profile.labels.name}_temporal"
elif name == "label_by_group":
    key = f"label_{profile.labels.name}_by_group"
else:
    key = name
```

`pipeline.py`:

```python
def run_pipeline(profile: ProjectProfile) -> dict:
    config = PipelineConfig.from_project(profile)
    # load and preprocess exactly as now, using config.language_detection
    # aggregate
    if messages.empty:
        return _write_empty_results(profile, config)
    embeddings = build_embeddings(...)
    context = StageContext(profile=profile, embeddings=embeddings, random_state=config.random_state)
    enriched = run_stages(docs, list(profile.enrichment), context)
    topic_labels = generate_topic_labels(...)
    analyses = compute_analysis(enriched, profile)
    metrics = compute_metrics(enriched, embeddings, config, len(messages))
    export_results(enriched, analyses, metrics, topic_labels, config, profile)
```

`_write_empty_results` creates the standard document/analysis frames with their columns, writes `metrics.json` with zero counts, and returns the same dict shape. This is what makes the empty-CSV case pass.

`export.py` writes `config_resolved.json` with `profile.to_dict()` merged with runtime, and calls `export_texts_by_entity` when `entities` is present. `metrics.py` keeps working because `topics` is required.

`run_pipeline.py` takes `--project` instead of `--config`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_pipeline_topic_agnostic.py tests/test_pipeline_smoke.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/analysis.py src/pipeline.py src/export.py src/metrics.py src/config.py run_pipeline.py tests/test_pipeline_topic_agnostic.py tests/test_pipeline_smoke.py
git commit -m "refactor: run analysis from project profile"
```

---

### Task 9: Discovery service

**Files:**
- Create: `src/discovery.py`
- Modify: `scripts/search_vk_groups.py`
- Create: `tests/test_discovery.py`

**Interfaces:**
- Consumes: `ProjectProfile`, `RelevanceProfile`, `VKCatalogSearcher`, `VKClient`, `evaluate_group`.
- Produces: `SearchRow` (same fields as today); `prefilter(candidates, min_members, min_relevance, max_candidates, relevance_profile)`; `decide(activity, relevance, min_relevance)`; `run_discovery(profile, ...) -> list[SearchRow]`; `write_csv(rows, path)`.
- `run_discovery` raises `ProfileError` when `profile.relevance` is `None`; it uses `profile.city_id` when `--no-api` is set, so no token is needed for a project that declares `city_id`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_discovery.py
from pathlib import Path

from src.discovery import decide, prefilter
from src.group_relevance import RelevanceResult
from src.profiles import RelevanceProfile
from src.vk_search import GroupCandidate, VKCatalogSearcher


def test_prefilter_keeps_only_relevant_candidates():
    profile = RelevanceProfile.from_yaml(
        Path(__file__).parents[1] / "projects" / "migration_georgia" / "relevance.yaml"
    )
    candidates = [
        GroupCandidate(1, "a", "Подслушано Тбилиси", "Общение", 1000, False, "Тбилиси"),
        GroupCandidate(2, "b", "Клуб рыбалки", "Хобби", 1000, False, "Тбилиси"),
    ]
    selected = prefilter(candidates, 0, 25, 10, profile)
    assert [candidate.group_id for candidate in selected] == [1]


def test_search_many_merges_duplicate_group_ids(monkeypatch):
    searcher = VKCatalogSearcher(delay=0)
    monkeypatch.setattr(
        searcher,
        "search",
        lambda query, city_id=None: [
            GroupCandidate(1, "same", "Подслушано Тбилиси", "Общение", 1000, False, query)
        ],
    )
    merged = searcher.search_many(["Тбилиси", "общение"], city_id=None)
    assert len(merged) == 1
    assert merged[0].query == "Тбилиси | общение"


def test_decide_rejects_low_relevance():
    final, verdict = decide(80, RelevanceResult(10, False, "", []), 25)
    assert verdict == "reject"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_discovery.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.discovery'`.

- [ ] **Step 3: Move discovery logic from the script**

Move `SearchRow`, `prefilter`, `inspect_candidate`, `decide`, `write_csv`, `resolve_city` into `src/discovery.py`. Keep `scripts/search_vk_groups.py` as an argument-parsing wrapper that loads the profile and calls `run_discovery`. `run_discovery` accepts `profile`, `queries`, `count`, `min_members`, `min_relevance`, `max_candidates`, `delay`, `output`, `no_api`, `token`. It merges candidates by `group_id` and collects per-candidate `RuntimeError` messages instead of aborting.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_discovery.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/discovery.py scripts/search_vk_groups.py tests/test_discovery.py
git commit -m "refactor: extract VK discovery service"
```

---

### Task 10: Single CLI

**Files:**
- Create: `vk_research.py`
- Create: `src/cli.py`
- Create: `tests/test_cli.py`
- Modify: `scripts/collect_vk.py`
- Modify: `run_pipeline.py`

**Interfaces:**
- Consumes: `ProjectProfile`, `run_discovery`, `collect_group`, `write_outputs`, `run_pipeline`.
- Produces: `build_parser()`, `main(argv: list[str] | None = None) -> int`; subcommands `discover`, `collect`, `analyze`.
- `collect` uses `profile.groups` when `--group` is absent; writes to `profile.input_csv.parent` and `profile.raw_dir`.
- `analyze` accepts `--input` to override `profile.input_csv` for ad-hoc files.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cli.py
import shutil
from pathlib import Path

from src.cli import build_parser, main

FIXTURE = Path(__file__).parent / "fixtures" / "project_minimal"


def test_parser_has_all_subcommands():
    parser = build_parser()
    assert parser.parse_args(["discover", "--project", "x"]).command == "discover"
    assert parser.parse_args(["collect", "--project", "x"]).command == "collect"
    assert parser.parse_args(["analyze", "--project", "x"]).command == "analyze"


def test_analyze_runs_project(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(FIXTURE, project)
    code = main(["analyze", "--project", str(project)])
    assert code == 0
    assert (project / "output" / "documents_enriched.csv").exists()


def test_missing_project_returns_2(tmp_path):
    assert main(["analyze", "--project", str(tmp_path / "missing")]) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_cli.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.cli'`.

- [ ] **Step 3: Implement the CLI**

`build_parser` uses `argparse` with `dest="command"`. `main` loads the profile, catches `ProfileError`/`FileNotFoundError`, prints to stderr and returns 2. `collect` loops over refs, catches `RuntimeError` per group, and still writes outputs. `run_pipeline.py` becomes a thin wrapper around `analyze`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_cli.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add vk_research.py src/cli.py tests/test_cli.py scripts/collect_vk.py run_pipeline.py
git commit -m "feat: add unified research CLI"
```

---

### Task 11: Wire the migration project, docs, and end-to-end check

**Files:**
- Create: `projects/migration_georgia/project.yaml`
- Create: `projects/migration_georgia/data/processed/.gitkeep`
- Create: `projects/migration_georgia/data/output/.gitkeep`
- Create: `projects/migration_georgia/data/raw/vk/.gitkeep`
- Create: `projects/migration_georgia/reports/.gitkeep`
- Modify: `README.md`
- Modify: `docs/data_dictionary.md`
- Create: `tests/test_migration_project_e2e.py`

**Interfaces:**
- Consumes: everything above.
- Produces: working `projects/migration_georgia` profile and updated user documentation.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_migration_project_e2e.py
import shutil
from pathlib import Path

from src.pipeline import run_pipeline
from src.project import ProjectProfile

PROJECT = Path(__file__).parents[1] / "projects" / "migration_georgia"


def test_migration_project_runs_on_fixture(tmp_path):
    root = tmp_path / "migration"
    shutil.copytree(PROJECT, root)
    shutil.copy(Path(__file__).parent / "fixtures" / "smoke.csv", root / "data" / "processed" / "vk_comments.csv")
    profile = ProjectProfile.from_yaml(root / "project.yaml")
    run_pipeline(profile)
    assert (root / "data" / "output" / "label_driver_distribution.csv").exists()
    assert (root / "data" / "output" / "entity_frequency.csv").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_migration_project_e2e.py -q`
Expected: FAIL with `ProfileError: ... project.yaml not found`.

- [ ] **Step 3: Create the project and update docs**

`project.yaml` uses the paths from the spec, `queries` copied from `queries.txt`, `city: Тбилиси`, `city_id: 1965294`, `groups: []`, `labels: labels.yaml`, `gazetteer: gazetteer.yaml`, `relevance: relevance.yaml`, `sentiment: sentiment.yaml`, and all analyses from the spec. Create `data/processed`, `data/output`, `data/raw/vk` as needed.

Update README:

- replace `python run_pipeline.py --config configs\config.yaml` with
  `python vk_research.py analyze --project projects\migration_georgia`;
- replace search command with
  `python vk_research.py discover --project projects\migration_georgia`;
- replace collect command with
  `python vk_research.py collect --project projects\migration_georgia --months 24 --max-posts 300`;
- add a short "Новый проект" section: copy `projects/migration_georgia`, change `name`, `queries`, and the four YAML files;
- mark old `configs/config.yaml` and scripts as deprecated.

Update `docs/data_dictionary.md` with `label_<name>`, `entities`, and the new output names.

- [ ] **Step 4: Run the full suite and a manual smoke check**

Run:

```bash
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe vk_research.py analyze --project projects\migration_georgia
```

Expected: all tests PASS; the command exits 0 and writes `documents_enriched.csv`, `label_driver_distribution.csv`, and `metrics.json`.

- [ ] **Step 5: Commit**

```bash
git add projects/migration_georgia README.md docs/data_dictionary.md tests/test_migration_project_e2e.py
git commit -m "docs: wire migration project and new CLI"
```

---

## Self-Review

- **Spec coverage:** каноническая схема и мультиисточники сознательно отложены; тема, словари, реестры, CLI и миграционный профиль покрыты задачами 1–11.
- **Step scan:** каждый шаг содержит один тест, одну команду или одну реализацию с точной сигнатурой.
- **Type consistency:** `ProfileError`, `RelevanceProfile`, `LabelSet`, `Gazetteer`, `SentimentLexicon`, `ProjectProfile`, `StageContext`, `run_stages`, `compute_analysis`, `run_pipeline` используются с одинаковыми именами во всех задачах.
- **Review Focus:** отсутствующий YAML — Task 1/7; отключённые словари — Task 7/8; пустой CSV — Task 8; текст без совпадений — Task 4/5; дубликаты и ошибки групп — Task 9.
- **Proportion:** план описывает интерфейсы и тесты, а не тела функций; данные миграционного профиля копируются из существующих модулей.
