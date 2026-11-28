# Тетрадь-отчёт по аренде Красноярска — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Собрать `notebooks/krasnoyarsk_rent.ipynb` — одну выполняемую тетрадь, которая читается научным руководителем сверху вниз и показывает, откуда данные, как из текста получается объявление и что показал анализ.

**Architecture:** Тетрадь не считает ничего своего: она зовёт функции `src/rent/*`, те же, что CLI. Ради этого три вещи в коде становятся публичными и пригодными для ноутбука: чтение постов, поиск корня репозитория и построение фигур отдельно от сохранения в файл. Тетрадь коммитится выполненной, рядом кладётся HTML-версия.

**Tech Stack:** Python 3.11 (.venv), pandas, matplotlib, nbformat/nbconvert/jupyterlab (только для тетради), pytest.

**Spec:** `docs/superpowers/specs/2026-11-28-rent-notebook-design.md`

## Global Constraints

- Новых зависимостей в `requirements.txt` нет; Jupyter живёт в отдельном `requirements-notebook.txt`.
- Числа в тетради не пересчитываются вручную: только вызовы `src.rent.aggregate` / `report` / `clean`.
- В ячейках никогда не печатается таблица целиком: только `head()`; `ads.csv` — 136 938 строк.
- Весь текст тетради — по-русски, обращение к читателю на «вы», без «запустите ячейку выше» вне раздела воспроизводимости.
- Ключевые цифры в выводах подставляются из переменных через `IPython.display.Markdown(f"...")`, руками не пишутся.
- `REBUILD = False` и живой сбор — по умолчанию выключены: тетрадь должна открываться и выполняться на уже собранных данных.
- Коммит после каждой задачи; сообщения в стиле `feat(rent): ...` / `docs(rent): ...`.

## Review Focus

- `ads.csv` отсутствует или переименован → ожидание: понятная ошибка с указанием команды `rent build`, а не `FileNotFoundError` из pandas.
- Тетрадь запущена из другого каталога (из `notebooks/`, из корня, из VS Code) → ожидание: корень находится, импорты работают.
- Пустой или частичный `data/rent/raw/` (сбор прерван) → ожидание: раздел данных показывает, что есть, и не падает на отсутствующем `meta.json`.
- В `ads.csv` пустой `district` (все NaN) → ожидание: раздел районов сообщает об этом, а не падает на `groupby`.
- Месяц с числом объявлений ниже порога 30 → ожидание: месяц помечен в тексте, а не тихо исчезает из графика.
- Импорт `src.rent.report` внутри ноутбука → ожидание: фигуры показываются inline, Agg не включается.

---

### Task 1: Публичное чтение постов

**Files:**
- Modify: `src/rent/collect.py` (добавить функцию после `_read_rows`)
- Modify: `src/rent/cli.py:44-55` (удалить `_read_posts`, импортировать новую)
- Test: `tests/test_rent_collect.py`

**Interfaces:**
- Produces: `read_posts(raw_dir: Path) -> list[dict[str, Any]]` — читает все `*.jsonl` в каталоге по алфавиту, пропускает пустые строки и битый JSON, возвращает список словарей.

- [ ] **Step 1: Написать падающий тест**

```python
def test_read_posts_skips_blank_and_broken_lines(tmp_path):
    (tmp_path / "a.jsonl").write_text(
        '{"post_id": 1}\n\n{ broken\n{"post_id": 2}\n', encoding="utf-8"
    )
    (tmp_path / "b.jsonl").write_text('{"post_id": 3}\n', encoding="utf-8")
    posts = read_posts(tmp_path)
    assert [post["post_id"] for post in posts] == [1, 2, 3]


def test_read_posts_returns_empty_for_missing_dir(tmp_path):
    assert read_posts(tmp_path / "nope") == []
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_collect.py::test_read_posts_skips_blank_and_broken_lines -v`
Expected: FAIL — `NameError` / `ImportError`: `read_posts`.

- [ ] **Step 3: Реализовать `read_posts` в `src/rent/collect.py`**

Тело — перенести из `cli._read_posts` без изменений, добавив `if not raw_dir.is_dir(): return []`. В `cli.py` заменить `_read_posts(config.raw_dir)` на `read_posts(config.raw_dir)` и добавить импорт.

- [ ] **Step 4: Прогнать тесты**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_collect.py -q`
Expected: PASS, остальные тесты файла не сломались.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/collect.py src/rent/cli.py tests/test_rent_collect.py
git commit -m "feat(rent): expose read_posts for reuse outside the CLI"
```

---

### Task 2: Поиск корня репозитория

**Files:**
- Modify: `src/rent/config.py` (добавить функцию в конец)
- Test: `tests/test_rent_config.py`

**Interfaces:**
- Produces: `repo_root(start: Path | None = None) -> Path` — ближайший каталог вверх от `start` (по умолчанию `Path.cwd()`), содержащий `src/rent/__init__.py`; если не найден — `ConfigError`.

- [ ] **Step 1: Написать падающий тест**

```python
def test_repo_root_finds_project_from_notebooks_dir():
    root = Path(__file__).resolve().parents[1]
    assert repo_root(root / "notebooks") == root


def test_repo_root_raises_outside_project(tmp_path):
    with pytest.raises(ConfigError):
        repo_root(tmp_path)
```

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_config.py::test_repo_root_finds_project_from_notebooks_dir -v`
Expected: FAIL — `repo_root` не определён.

- [ ] **Step 3: Реализовать `repo_root` в `src/rent/config.py`**

Подниматься по `start.resolve().parents`, проверяя `(candidate / "src" / "rent" / "__init__.py").is_file()`; при исчерпании — `ConfigError("Не удалось найти корень проекта: ...")`.

- [ ] **Step 4: Прогнать тесты**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_config.py -q`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/config.py tests/test_rent_config.py
git commit -m "feat(rent): locate repo root for scripts and notebooks"
```

---

### Task 3: Фигуры отдельно от файлов

**Files:**
- Modify: `src/rent/report.py:1-30,178-242` (импорты, `write_plots`, новые функции)
- Test: `tests/test_rent_report.py`

**Interfaces:**
- Produces: `monthly_figure(ads: pd.DataFrame) -> plt.Figure`, `districts_figure(ads) -> plt.Figure`, `seasonality_figure(ads) -> plt.Figure`, `composition_figure(ads) -> plt.Figure`. Первые три принимают основную выборку (`clean_ads`), последняя — сырые `ads`, как сейчас в `write_plots`.
- Produces: `load_ads(out_dir: Path | str) -> pd.DataFrame` — читает `ads.csv` из каталога вывода; если файла нет, поднимает `ConfigError` с подсказкой про `rent build`.
- `write_plots(ads, out_dir) -> list[Path]` сохраняет те же четыре PNG в прежнем порядке.

- [ ] **Step 1: Написать падающие тесты**

```python
def test_figures_return_figures_with_data(tmp_path):
    ads = _sample_ads()  # фикстура, которой пользуются существующие тесты файла
    main = clean_ads(ads)
    monthly = monthly_figure(main)
    assert isinstance(monthly, Figure)
    assert monthly.axes[0].get_title()
    assert districts_figure(main).axes[0].get_lines()
    assert seasonality_figure(main).axes[0].patches
    assert composition_figure(ads).axes[0].get_lines()


def test_load_ads_points_to_build_command(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_ads(tmp_path)
    assert "rent build" in str(exc.value)


def test_report_does_not_force_agg_inside_ipython():
    script = (
        "import sys, types\n"
        "sys.modules['IPython'] = types.ModuleType('IPython')\n"
        "import matplotlib; calls = []\n"
        "matplotlib.use = lambda *a, **k: calls.append(a)\n"
        "import src.rent.report\n"
        "assert not calls, calls\n"
    )
    result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
```

где `ROOT = Path(__file__).resolve().parents[1]`, а `Figure` импортируется из `matplotlib.figure`.

- [ ] **Step 2: Запустить и убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -k "figures or agg" -v`
Expected: FAIL — `ImportError: cannot import name 'monthly_figure'`, затем падение теста про Agg.

- [ ] **Step 3: Разделить построение и сохранение в `src/rent/report.py`**

Каждая `*_figure` содержит текущий код `fig, ax = plt.subplots(...)` … `ax.grid(...)` и возвращает `fig`. `write_plots` вызывает их, затем `_save(fig, target / "<имя>.png")` в прежнем порядке. Заголовки, подписи и цвета не меняются — существующий `test_writes_four_png` должен пройти без правок.

`load_ads` — шесть строк: `Path(out_dir) / "ads.csv"`, проверка `is_file()`, `pd.read_csv(..., low_memory=False)`; в сообщении об ошибке — путь и `rent build`.

Бэкенд: заменить `matplotlib.use("Agg")` на

```python
if "IPython" not in sys.modules:
    matplotlib.use("Agg")
```

(`import sys` рядом с `import re`).

- [ ] **Step 4: Прогнать тесты**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -q`
Expected: PASS, включая `test_writes_four_png` без изменений.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/report.py tests/test_rent_report.py
git commit -m "feat(rent): separate figure building from file output for notebooks"
```

---

### Task 4: Окружение тетради

**Files:**
- Create: `requirements-notebook.txt`
- Modify: `.gitignore` (ничего не нужно; проверить, что `notebooks/` не игнорируется)

**Interfaces:**
- Produces: установленный `jupyterlab`/`nbconvert` в `.venv`, работающая команда `python -m nbconvert --version`.

- [ ] **Step 1: Создать `requirements-notebook.txt`**

```
jupyterlab>=4.0
nbconvert>=7.0
ipykernel>=6.0
```

- [ ] **Step 2: Установить и проверить**

Run: `.venv\Scripts\python.exe -m pip install -r requirements-notebook.txt`
Run: `.venv\Scripts\python.exe -m nbconvert --version`
Expected: печатает версию 7.x, установка без ошибок.

- [ ] **Step 3: Проверить, что ядро видит проект**

Run: `.venv\Scripts\python.exe -c "import src.rent.report, src.rent.aggregate; print('ok')"` из корня.
Expected: `ok`.

- [ ] **Step 4: Коммит**

```bash
git add requirements-notebook.txt
git commit -m "chore: add notebook dependencies"
```

---

### Task 5: Тетрадь, разделы 0–4

**Files:**
- Create: `notebooks/krasnoyarsk_rent.ipynb`

**Interfaces:**
- Consumes: `repo_root` (Task 2), `read_posts` (Task 1), `monthly_figure` и др. (Task 3).
- Produces: тетрадь с ячейками разделов 0–4, валидный JSON, выполняемая до конца на реальных данных.

Содержание (каждая кодовая ячейка предваряется markdown «что делаем / зачем / на что смотреть»):

- §0 Заголовок: что это за документ, кто автор-исполнитель, период, город, что можно не запускать.
- §1 Вопрос и рамки: запрашиваемые ставки, а не сделки; почему аренда и почему Красноярск.
- §2 Данные: `load_rent_config`, таблица объёмов по группам из `*.meta.json`, период; отдельная ячейка живого сбора под флагом `RECOLLECT = False`.
- §3 Парсинг: две реальные строки из `read_posts` с `parse_ad` → таблица полей; объяснение правил цены, площади, комнат, флагов.
- §4 География: `GeoResolver.from_csv`, три примера текста → район/улица/город; покрытие из `quality.json`, если он есть.

Проверка после создания: `python -c "import json; json.load(open('notebooks/krasnoyarsk_rent.ipynb', encoding='utf-8'))"` и
`.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 notebooks/krasnoyarsk_rent.ipynb`
— выполняется без ошибок (разделов 6+ ещё нет, поэтому быстро).

- [ ] **Step 1: Написать ячейки §0–§4 в JSON тетради**

- [ ] **Step 2: Проверить валидность JSON**

Run: `.venv\Scripts\python.exe -c "import json; nb=json.load(open('notebooks/krasnoyarsk_rent.ipynb', encoding='utf-8')); print(len(nb['cells']))"`
Expected: число ячеек, без исключения.

- [ ] **Step 3: Выполнить тетрадь**

Run: `.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 notebooks/krasnoyarsk_rent.ipynb`
Expected: `Writing ...krasnoyarsk_rent.ipynb`, ни одной ячейки с `output_type: error`.

- [ ] **Step 4: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb
git commit -m "feat(rent): notebook sections on data, parsing and geography"
```

---

### Task 6: Тетрадь, разделы 5–8

**Files:**
- Modify: `notebooks/krasnoyarsk_rent.ipynb` (вставить новые ячейки перед закрытием `cells`)

**Interfaces:**
- Consumes: `build_ads`, `clean_ads`, `quality_report`, `monthly_table`, `district_table`, `rooms_table`, `monthly_figure`, `districts_figure`.

- §5 Чистка: воронка постов → объявлений → чистой выборки; флаг `REBUILD` для пересборки из сырья; что отброшено (`build_stats.json`) и почему; дедупликация на одном примере.
- §6 Динамика: `monthly_table`, таблица `head`/`tail`, график `monthly_figure`, рост медианы и цены за м², `index_table` как контроль состава.
- §7 Районы: `district_table` по годам, `districts_figure`, разрыв между районами.
- §8 Комнатность и сегменты: `rooms_table`, доли студий из `composition_table`, отдельно комнаты и посуточная аренда с объяснением, почему они не смешиваются с медианой.

- [ ] **Step 1: Дописать ячейки §5–§8**

- [ ] **Step 2: Выполнить тетрадь целиком**

Run: `.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=900 notebooks/krasnoyarsk_rent.ipynb`
Expected: без ошибок; время выполнения тетради без `REBUILD` — до 3 минут.

- [ ] **Step 3: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb
git commit -m "feat(rent): notebook sections on cleaning, dynamics and districts"
```

---

### Task 7: Тетрадь, разделы 9–13

**Files:**
- Modify: `notebooks/krasnoyarsk_rent.ipynb`

**Interfaces:**
- Consumes: `seasonality_table`, `seasonality_figure`, `composition_table`, `composition_figure`, `quality.json`, `audit_errors.json`, `unknown_streets_table`, `write_readme`-текст оговорок.

- §9 Сезонность: `seasonality_table`, график, оговорка про неполные 2021 и 2026 и про `n_years`.
- §10 Качество: `quality.json` (доли цены/площади, покрытие района), аудит 200 объявлений, сверка по группам 2025–2026, топ неизвестных улиц.
- §11 Ограничения: выжившие объявления, запрашиваемые цены, пересечение групп, реклама.
- §12 Выводы: 6–8 пунктов, собранных `Markdown(f"...")` из посчитанных переменных.
- §13 Воспроизводимость: команды CLI, версии pandas/matplotlib/Python, время выполнения, перечень артефактов.

Ячейка проверки из §10 должна сравнивать число объявлений в тетради с `quality.json` и печатать «совпадает»/«расходится», чтобы расхождение было видно читателю.

- [ ] **Step 1: Дописать ячейки §9–§13**

- [ ] **Step 2: Выполнить тетрадь целиком**

Run: `.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=900 notebooks/krasnoyarsk_rent.ipynb`
Expected: без ошибок.

- [ ] **Step 3: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb
git commit -m "feat(rent): notebook sections on seasonality, quality and conclusions"
```

---

### Task 8: HTML-версия и сходимость чисел

**Files:**
- Create: `notebooks/krasnoyarsk_rent.html`
- Modify: `notebooks/krasnoyarsk_rent.ipynb` (ячейка сверки, если её не хватает)

- [ ] **Step 1: Собрать HTML**

Run: `.venv\Scripts\python.exe -m nbconvert --to html notebooks/krasnoyarsk_rent.ipynb --output krasnoyarsk_rent.html`
Expected: файл создан, размер — единицы мегабайт.

- [ ] **Step 2: Проверить, что в HTML есть графики и таблицы**

Run: `.venv\Scripts\python.exe -c "from pathlib import Path; t=Path('notebooks/krasnoyarsk_rent.html').read_text(encoding='utf-8'); print(t.count('data:image/png'), 'Выводы' in t)"`
Expected: минимум `4` и `True`.

- [ ] **Step 3: Сверить числа с артефактами**

Run: `.venv\Scripts\python.exe -c "import json; q=json.load(open('projects/krasnoyarsk_rent/data/rent/out/quality.json', encoding='utf-8')); print(q['ads_clean'])"`
Expected: `75308`; то же число в ячейке сверки тетради.

- [ ] **Step 4: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb notebooks/krasnoyarsk_rent.html
git commit -m "docs(rent): executed notebook and HTML export"
```

---

### Task 9: Финальная проверка

- [ ] **Step 1: Все тесты**

Run: `.venv\Scripts\python.exe -m pytest -q`
Expected: PASS, число тестов больше 149.

- [ ] **Step 2: CLI не сломан**

Run: `.venv\Scripts\python.exe -m vk_research rent report --config projects/krasnoyarsk_rent/rent.yaml` (или `python vk_research.py ...`)
Expected: те же 13 таблиц и 4 PNG перезаписаны, код возврата 0.

- [ ] **Step 3: Дерево чистое**

Run: `git status --short`
Expected: пусто.
