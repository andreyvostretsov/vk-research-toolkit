# VK Research Toolkit

Учебный исследовательский проект: сбор публичных данных VK и анализ дискурса
без привязки к одной теме. Тема задаётся файлами проекта в `projects/<name>/`,
а не правкой Python-кода.

Текущий профиль — русскоязычная миграция в Грузию (Тбилиси). Его можно
использовать как пример и как основу для новой темы.

## Что уже есть

- единый CLI: `discover`, `collect`, `analyze`;
- автоматический поиск сообществ VK по ключевым словам;
- сбор постов и комментариев;
- чистка текста, определение языка, анонимизация автора;
- темы (TF-IDF + KMeans), тональность, произвольные словарные метки и сущности;
- экспорт таблиц, JSON-метрик и графиков;
- тесты на конфиг, профили, пайплайн, discovery и CLI.

## Установка

```cmd
cd /d D:\vk_migration_research
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Опционально, для семантических эмбеддингов:

```cmd
pip install -r requirements-nlp.txt
```

## Настройка VK

Для чтения публичных стен и комментариев достаточно **сервисного ключа**
мини-приложения. Бизнес-аккаунт не нужен.

1. Создай мини-приложение на [dev.vk.com](https://dev.vk.com).
2. Открой настройки приложения → **Разработка → Ключи доступа**.
3. Скопируй **сервисный ключ**.
4. Скопируй `.env.example` в `.env` и вставь ключ:

```text
VK_TOKEN=...
VK_API_VERSION=5.199
```

`.env` уже в `.gitignore`.

## Быстрый старт

Все команды выполняются из корня проекта.

### 1. Найти сообщества

```cmd
.venv\Scripts\python.exe vk_research.py discover --project projects\migration_georgia
```

Скрипт берёт запросы и город из `projects/migration_georgia/project.yaml`,
собирает карточки через открытый каталог VK, отбрасывает закрытые и явно
нерелевантные сообщества, проверяет последние посты через API и пишет
`projects/migration_georgia/reports/group_search_results.csv`.

Только посмотреть кандидатов, без токена и без обращений к API:

```cmd
.venv\Scripts\python.exe vk_research.py discover --project projects\migration_georgia --no-api
```

Свои запросы:

```cmd
.venv\Scripts\python.exe vk_research.py discover --project projects\migration_georgia ^
  --query "релоканты Грузия" ^
  --query "ВНЖ Грузия" ^
  --max-candidates 40
```

Итоговая оценка: `0.6 * активность + 0.4 * релевантность`. Пометки
`recommended` / `borderline` / `candidate` / `reject` — это фильтр, а не
доказательство тематики. Перед сбором открой 2–3 группы и прочитай посты.

### 2. Собрать данные

```cmd
.venv\Scripts\python.exe vk_research.py collect --project projects\migration_georgia ^
  --group https://vk.com/overhearge ^
  --group https://vk.com/overheard_tbilisi ^
  --months 24 ^
  --max-posts 300
```

Если `--group` не указан, берутся группы из `groups:` в `project.yaml`.

Результат:

- `projects/migration_georgia/data/processed/vk_comments_full.csv` — все поля;
- `projects/migration_georgia/data/processed/vk_comments.csv` — 4 колонки
  `datetime,author,group,comment` для пайплайна;
- `projects/migration_georgia/data/processed/collection_log.json` — параметры;
- `projects/migration_georgia/data/raw/vk/<group>/` — сырые JSON.

### 3. Запустить анализ

```cmd
.venv\Scripts\python.exe vk_research.py analyze --project projects\migration_georgia
```

Можно передать другой CSV:

```cmd
.venv\Scripts\python.exe vk_research.py analyze --project projects\migration_georgia --input путь\к\файлу.csv
```

## Новый проект

Скопируй каталог и переименуй:

```cmd
xcopy /E /I projects\migration_georgia projects\my_topic
```

Затем отредактируй:

- `project.yaml` — имя, запросы, город, пути, список этапов и анализов;
- `labels.yaml` — свои категории и ключевые слова;
- `gazetteer.yaml` — свои места или сущности;
- `relevance.yaml` — что считать релевантным, что исключать;
- `sentiment.yaml` — словари тональности.

После этого запускай те же три команды с `--project projects\my_topic`.
Python-код менять не нужно.

### Как устроен `project.yaml`

```yaml
name: migration_georgia
timezone: Asia/Tbilisi
languages: [ru, en]
city: Тбилиси
city_id: 1965294

queries: [Тбилиси, Грузия, переезд]
groups: []

input_csv: data/processed/vk_comments.csv
output_dir: data/output
raw_dir: data/raw/vk
reports_dir: reports

relevance: relevance.yaml
labels: labels.yaml
gazetteer: gazetteer.yaml
sentiment: sentiment.yaml

enrichment: [topics, sentiment, labels, entities]
analysis: [topic_distribution, label_distribution, entity_frequency]

runtime:
  aggregation_mode: message
  min_text_length: 5
  n_topics: 10
  embedding_backend: tfidf
  random_state: 42
```

`labels`, `gazetteer` и `sentiment` можно не указывать, если соответствующий
этап не включён. `topics` в MVP обязателен.

## Выходы анализа

В `data/output/`:

- `documents_enriched.csv` — документы с темой, тональностью, метками и сущностями;
- `topic_distribution.csv`, `temporal_dynamics.csv`, `group_comparison.csv`;
- `label_<name>_distribution.csv`, `label_<name>_temporal.csv`,
  `label_<name>_by_group.csv` — например, `label_driver_distribution.csv`;
- `entity_frequency.csv`, `entity_by_group.csv`, `entity_sentiment.csv`,
  `entity_topics.csv`;
- `metrics.json`, `topic_labels.json`, `config_resolved.json`;
- `texts_by_entity/` — выборки текстов по сущностям.

## Режимы агрегации

В `runtime` проекта:

- `aggregation_mode: window` — документы по часовым окнам;
- `aggregation_mode: message` — одна строка на комментарий.

Для коротких комментариев и анализа авторов/мест лучше `message`, для тем —
сравни оба режима.

## Эмбеддинги

- `tfidf` — по умолчанию, быстро, только scikit-learn;
- `hash` — без зависимостей, для smoke-тестов;
- `sentence-transformers` — семантика, требует `requirements-nlp.txt`.

## Тесты

```cmd
.venv\Scripts\python.exe -m pytest -q
```

## Структура

```text
projects/<name>/    project.yaml, словари, данные и отчёты проекта
src/                сборщик, профили, этапы и аналитический пайплайн
scripts/            обёртки над старыми командами (устаревают)
tests/              тесты
docs/               словарь данных и проектные заметки
configs/            старый конфиг (устарел)
```

## Устаревшие команды

Старые `configs/config.yaml`, `configs/groups.yaml`, `configs/search_queries.txt`
и скрипты `scripts\collect_vk.py`, `scripts\search_vk_groups.py`,
`scripts\rank_vk_groups.py`, `run_pipeline.py` оставлены для совместимости.
Новые команды — только через `vk_research.py`.

## Ограничения baseline

- тональность — маленький словарь, без контекста и отрицаний;
- метки — regex по ключевым словам, а не понимание смысла;
- темы — KMeans по TF-IDF, число тем фиксировано;
- сущности — словарь, без NER и геокодирования;
- VK — единственный источник, без Telegram/YouTube;
- выборка групп не репрезентативна;
- VK API отдаёт только текущие комментарии.

Эти ограничения нужно явно писать в отчёте. Следующие шаги — ручная разметка
100–200 сообщений, проверка kappa/F1 и замена одного слоя на более сильный метод.

## Академическая честность

Код проекта использует модули и идеи Migration Research Stand. При сдаче работы
укажи это в разделе «Инструменты» и опиши, что именно было перенесено и что
изменено.
