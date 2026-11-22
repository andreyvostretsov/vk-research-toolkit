# VK Migration Discourse Research

Учебный исследовательский проект: сбор публичных данных VK и анализ дискурса
русскоязычной миграции в Грузии (Тбилиси).

Проект вырос из `D:\migration` (Migration Research Stand). Из исходного стенда
перенесено только аналитическое ядро; веб-интерфейс, агенты, литературный поиск
и discovery не используются.

Пример исследовательского вопроса: «Как в русскоязычных VK-сообществах Тбилиси
обсуждают районы, аренду и легализацию: какие места оценивают положительно, какие
проблемы называют и как это меняется во времени».

## Что уже есть

- сборщик постов и комментариев VK (`scripts/collect_vk.py`);
- чистка текста, определение языка, анонимизация автора;
- агрегация в часовые документы или режим «одно сообщение = одна запись»;
- baseline-темы (TF-IDF + KMeans), тональность, миграционные драйверы, топонимы Грузии;
- экспорт таблиц, JSON-метрик и графиков;
- smoke-тесты пайплайна и сборщика.

## Установка

```powershell
cd D:\vk_migration_research
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Опционально, для семантических эмбеддингов:

```powershell
pip install -r requirements-nlp.txt
```

## Настройка VK

Для чтения публичных стен и комментариев достаточно **сервисного ключа**
мини-приложения. Бизнес-аккаунт не нужен.

1. Создай **мини-приложение** на [dev.vk.com](https://dev.vk.com).
2. Открой настройки приложения → **Разработка → Ключи доступа**.
3. Скопируй **сервисный ключ**.
4. Скопируй `.env.example` в `.env` и вставь ключ:

```text
VK_TOKEN=...
VK_API_VERSION=5.199
```

`.env` уже в `.gitignore`.

Проверка:

```text
https://api.vk.com/method/wall.get?owner_id=-22822305&count=3&access_token=КЛЮЧ&v=5.199
```

## Отбор групп

Сервисный токен не умеет искать сообщества (`groups.search` возвращает
`Access denied`), поэтому кандидатов находи вручную в поиске VK: раздел
«Сообщества», запросы «Тбилиси», «Грузия», «релоканты», «жизнь в Тбилиси»,
«Тбилиси вопросы», «Тбилиси мамы».

Заполни `configs/group_candidates.txt` — по одной ссылке на строку — и запусти
ранжирование:

```powershell
python scripts\rank_vk_groups.py
```

Скрипт смотрит последние 30 постов, считает долю постов с комментариями,
среднее число комментариев, свежесть и размер группы. Результат:
`reports/group_candidates.csv` и пометки `recommended` / `borderline` / `reject`.

Ориентир для отбора: публичная группа, посты за последние 1–2 месяца,
комментарии хотя бы у 30% постов, в среднем 1+ комментарий на пост. После
ранжирования всё равно открой 2–3 лучшие группы и прочитай тексты постов:
алгоритм не отличает обсуждение от рекламы.

## Сбор данных

Пилот на одной группе за один месяц:

```powershell
python scripts\collect_vk.py --group https://vk.com/example --months 1 --max-posts 50
```

Несколько групп:

```powershell
python scripts\collect_vk.py `
  --group https://vk.com/group_one `
  --group https://vk.com/group_two `
  --months 6 `
  --max-posts 300
```

Результат:

- `data/processed/vk_comments_full.csv` — все поля;
- `data/processed/vk_comments.csv` — 4 колонки под пайплайн;
- `data/processed/collection_log.json` — параметры сбора;
- `data/raw/vk/<group>/comments.jsonl` — сырые комментарии.

Перед сбором проверь группы вручную: комментарии должны быть открыты, группа —
живая, тематика — релевантная. Список групп и критерии веди в
`configs/groups.yaml`.

## Запуск анализа

```powershell
python run_pipeline.py --config configs\config.yaml
```

Основные выходы в `data/output/`:

- `documents_enriched.csv` — документы с темой, тональностью, драйвером, топонимами;
- `topic_distribution.csv`, `temporal_dynamics.csv`, `group_comparison.csv`;
- `migration_driver_distribution.csv`;
- `toponym_frequency.csv`, `sentiment_per_toponym.csv`, `topics_per_toponym.csv`;
- `metrics.json`, `topic_labels.json`, `config_resolved.json`;
- `texts_by_toponym/` — выборки текстов по местам.

## Режимы агрегации

В `configs/config.yaml`:

- `aggregation_mode: window` — часовые документы, как в исходном стенде;
- `aggregation_mode: message` — одна строка на комментарий; лучше для анализа
  авторов, мест и отдельных высказываний.

Для чернового анализа на коротких комментариях начни с `message`, для тем —
сравни оба режима.

## Эмбеддинги

- `tfidf` — по умолчанию, быстро, только scikit-learn;
- `hash` — без зависимостей, только для smoke-тестов;
- `sentence-transformers` — лучше для семантики, требует `requirements-nlp.txt`
  и скачивания модели.

## Тесты

```powershell
pytest -q
```

## Структура

```text
configs/        config.yaml, groups.yaml, group_candidates.txt
data/raw/       сырые ответы VK
data/processed/ готовые CSV
data/output/    таблицы и графики
scripts/        collect_vk.py, rank_vk_groups.py, inspect_vk_group.py
src/            сборщик и аналитический пайплайн
tests/          smoke-тесты
docs/           словарь данных и заметки
reports/        черновики отчёта
```

## Ограничения baseline

- тональность — маленький словарь, без контекста и отрицаний;
- драйверы — regex по ключевым словам, а не понимание смысла;
- темы — KMeans по TF-IDF, число тем фиксировано;
- топонимы — словарь Грузии, без NER и геокодирования;
- выборка групп не репрезентативна для всех русскоязычных мигрантов;
- VK API отдаёт только текущие комментарии; удалённые и закрытые недоступны.

Эти ограничения нужно явно писать в отчёте. Следующие шаги — ручная разметка
100–200 сообщений, проверка kappa/F1 и замена одного слоя (тональность, темы
или топонимы) на более сильный метод.

## Академическая честность

Код проекта использует модули и идеи Migration Research Stand. При сдаче работы
укажи это в разделе «Инструменты» и опиши, что именно было перенесено и что
изменено.
