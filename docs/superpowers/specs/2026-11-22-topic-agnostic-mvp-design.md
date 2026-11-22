# MVP: приложение для сбора и анализа данных без привязки к теме

## Задача

Превратить текущий исследовательский пайплайн про миграцию в Грузию в
инструмент, где новая тема задаётся файлами проекта, а не правкой Python-кода.

Пользователь MVP — один исследователь, работающий из командной строки.
Источник данных — VK. Новый проект создаётся копированием каталога
`projects/<name>/` и редактированием YAML.

## Что болит сейчас

Тема «зашита» в четырёх местах:

1. `src/migration_drivers.py` — таксономия миграционных драйверов.
2. `src/toponyms.py` — словарь Грузии.
3. `src/group_relevance.py` — миграционные позитивные и негативные термины.
4. `src/pipeline.py` и `src/analysis.py` — жёсткий список этапов и отчётов.

Плюс `src/config.py` описывает один сценарий, а `scripts/*` содержат
миграционные значения по умолчанию.

## Границы MVP

Входит:

- `project.yaml` с запросами, городом, профилем релевантности, словарями,
  списком включённых этапов и отчётов;
- generic-классификатор по произвольному словарю;
- generic-извлечение сущностей по произвольному газеттире;
- настраиваемая тональность;
- реестр этапов и реестр анализов;
- один CLI: `vk_research.py discover | collect | analyze --project DIR`;
- профиль `projects/migration_georgia/`, воспроизводящий текущее поведение;
- тесты на конфиг, этапы, пайплайн и CLI.

Не входит:

- веб-интерфейс, многопользовательский режим, авторизация;
- Telegram, YouTube и другие источники;
- SQLite/инкрементальный сбор;
- LLM-разметка, новые модели эмбеддингов, автоматическая генерация запросов;
- переименование колонок `datetime/author/group/comment` — это следующий этап.

## Рассмотренные подходы

**A. Полная платформа.** Адаптеры источников, SQLite, фоновые задачи, веб-UI.
Даёт настоящий продукт, но это недели работы и не проверяет главную гипотезу:
можно ли менять тему без правки кода.

**B. Профили + реестр этапов (выбран).** Ядро остаётся прежним, доменные
словари и списки этапов уезжают в YAML. Тема становится данными. Это
минимальное изменение, которое проверяет идею и не ломает аналитику.

**C. Копия кода под каждую тему.** Быстро для одной темы, но каждая правка
ядра duplicated N раз. Отвергнуто.

## Архитектура

```text
projects/<name>/project.yaml
        |
        v
  ProjectProfile  --->  PipelineConfig (runtime)
        |
        +--> RelevanceProfile  (discover)
        +--> LabelSet         (labels stage)
        +--> Gazetteer        (entities stage)
        +--> SentimentLexicon (sentiment stage)
        |
        v
  load CSV -> preprocess -> aggregate -> embeddings (if topics)
        -> stages in project.enrichment order
        -> analyses in project.analysis order
        -> export
```

`ProjectProfile` — единственная точка, где тема превращается в параметры.
Этапы и анализы не знают о миграции; они получают профиль через контекст.

## Формат проекта

```yaml
name: migration_georgia
timezone: Asia/Tbilisi
languages: [ru, en]
city: Тбилиси
city_id: 1965294

queries:
  - Тбилиси
  - релоканты Грузия
  - ВНЖ Грузия

groups: []                 # можно заполнить вручную
input_csv: data/processed/vk_comments.csv
output_dir: data/output
raw_dir: data/raw/vk
reports_dir: reports

relevance: relevance.yaml
labels: labels.yaml
gazetteer: gazetteer.yaml
sentiment: sentiment.yaml

enrichment: [topics, sentiment, labels, entities]
analysis:
  - topic_distribution
  - temporal_dynamics
  - group_comparison
  - label_distribution
  - label_temporal
  - label_by_group
  - entity_frequency
  - entity_by_group
  - entity_sentiment
  - entity_topics

runtime:
  aggregation_mode: message
  time_window: 1h
  min_text_length: 5
  n_topics: 10
  embedding_backend: tfidf
  random_state: 42
  anonymization_salt: change-me
  save_interim_parquet: true
  make_plots: true
  max_rows: null
```

Пути внутри `project.yaml` разрешаются относительно каталога проекта.
`labels`, `gazetteer`, `sentiment` необязательны, если соответствующий этап
не включён. `relevance` обязателен для `discover`, но не для `analyze`.

## Интерфейсы

```python
class ProjectProfile:
    name: str
    root: Path
    timezone: str
    languages: tuple[str, ...]
    queries: tuple[str, ...]
    groups: tuple[str, ...]
    city: str | None
    city_id: int | None
    input_csv: Path
    output_dir: Path
    raw_dir: Path
    reports_dir: Path
    relevance: RelevanceProfile | None
    labels: LabelSet | None
    gazetteer: Gazetteer | None
    sentiment: SentimentLexicon | None
    enrichment: tuple[str, ...]
    analysis: tuple[str, ...]
    runtime: dict[str, Any]

    @classmethod
    def from_yaml(cls, path: Path) -> "ProjectProfile": ...

class RelevanceProfile:
    @classmethod
    def from_yaml(cls, path: Path) -> "RelevanceProfile": ...

class LabelSet:
    name: str
    labels: tuple[str, ...]
    keywords: dict[str, tuple[str, ...]]
    default: str

class Gazetteer:
    entries: tuple[GazetteerEntry, ...]

class SentimentLexicon:
    positive: frozenset[str]
    negative: frozenset[str]
```

Функции этапов:

```python
Stage = Callable[[pd.DataFrame, StageContext], pd.DataFrame]
StageContext(profile: ProjectProfile, embeddings: Any | None, random_state: int)
run_stages(df, names: list[str], context: StageContext) -> pd.DataFrame
```

Функции анализов:

```python
Analysis = Callable[[pd.DataFrame, ProjectProfile], pd.DataFrame]
compute_analysis(df, profile) -> dict[str, pd.DataFrame]
```

## Выходные файлы

Общие:

- `documents_enriched.csv`
- `topic_distribution.csv`, `temporal_dynamics.csv`, `group_comparison.csv`
- `label_<name>_distribution.csv`, `label_<name>_temporal.csv`,
  `label_<name>_by_group.csv`
- `entity_frequency.csv`, `entity_by_group.csv`, `entity_sentiment.csv`,
  `entity_topics.csv`
- `metrics.json`, `topic_labels.json`, `config_resolved.json`
- `texts_by_entity/<entity>.csv`

Для миграционного профиля `labels.name = driver`, поэтому появляется
`label_driver_distribution.csv`. Старые имена `migration_driver_*`
считаются устаревшими и в MVP не поддерживаются.

## Ошибки и поведение

- Ошибка конфига (`ProfileError`) выводится до сетевых запросов и завершает
  команду с кодом 2.
- Одна недоступная VK-группа не прерывает сбор остальных; ошибка попадает
  в `collection_log.json`.
- Пустой входной CSV не падает: пайплайн пишет пустые таблицы и нулевые
  метрики.
- Текст без совпадений по словарю получает `default`-метку, а не исключение.
- Дубликаты групп из разных запросов схлопываются по `group_id`.

## Критерии готовности

1. Новый проект создаётся копированием `projects/example/` и правкой YAML,
   без изменений в `src/`.
2. `python vk_research.py analyze --project projects/migration_georgia`
   проходит на существующих данных.
3. `python vk_research.py discover --project ... --no-api` работает без токена.
4. `pytest -q` зелёный.
5. README описывает новый способ запуска, старые скрипты помечены как
   устаревшие.
