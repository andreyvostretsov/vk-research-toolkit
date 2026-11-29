# Тихая тетрадь — план

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline, как в этом проекте).

**Goal:** Сделать тетрадь пригодной для доклада с экрана: код свёрнут, у каждого раздела заметный якорь, в двух таблицах выделена строка, о которой говорит текст.

**Architecture:** Оформление живёт в `src/rent/report.py` (`mark_row`), тетрадь только вызывает его и показывает результат. Скрытие кода — метаданные ячеек `jupyter.source_hidden`, которые JupyterLab 4 читает штатно. Правки тетради делаются скриптом по JSON и проверяются по числам.

**Tech Stack:** Python 3.11, pandas 3.1 (Styler), JupyterLab 4.6.6, nbconvert 7.17.2, pytest.

**Spec:** `docs/superpowers/specs/2026-11-29-rent-notebook-quiet-design.md`

## Global Constraints

- Все тексты по-русски, без обращений «запустите ячейку».
- Тетрадь не считает статистику: только вызовы библиотеки, показ таблиц и оформление. Всё новое оформление — в `src/rent/report.py`.
- `pytest -q` зелёный после каждой задачи; коммит после каждой задачи; ветка `feature/rent-notebook`.
- После правок тетрадь исполняется целиком: 102 ячейки, 0 ошибок, 6 картинок. Число ячеек не меняется — правки идут внутрь существующих.
- Новых чисел в тексте не появляется: все восемь якорей уже называют своё число.
- `cell.metadata["jupyter"]["source_hidden"] = True` ставится последним шагом, после прогона.
- `scratch/` не коммитится.

## Review Focus

- **Тетрадь открывают в JupyterLab старше 4.0 или в VS Code.** Метаданные не читаются — код просто остаётся видимым. Тетрадь не должна от этого ломаться: правка только в метаданных, ни одного нового обязательного поля.
- **«Expand All Code Cells» и повторное сохранение.** Lab снимает `source_hidden` при раскрытии и пишет файл заново. Это штатное поведение; проверка задачи 4 фиксирует, что файл после этого остаётся валидным, а метаданные восстанавливаются тем же скриптом.
- **`mark_row` с подписью, которой нет в данных.** Район или группа могли исчезнуть после пересборки. Ожидание — `KeyError` с подписью в тексте, а не молча невыделенная таблица.
- **Пустая таблица.** Если район не определён ни у одного объявления, ветка тетради печатает сообщение и до `mark_row` не доходит; `mark_row` на пустом фрейме обязан дать `KeyError`, а не `IndexError` из недр pandas.
- **HTML-экспорт.** `nbconvert` не читает `source_hidden`, поэтому в HTML код обязан остаться видимым, а выделенная строка — видимой тоже (Styler рендерится в HTML).

---

### Task 1: `report.mark_row`

**Files:**
- Modify: `src/rent/report.py` (новая функция рядом с `write_plots`, перед `load_ads`)
- Test: `tests/test_rent_report.py`

**Interfaces:**
- Consumes: ничего из предыдущих задач.
- Produces: `mark_row(frame: pd.DataFrame, label: Any) -> Styler` — тот же фрейм, обёрнутый в Styler; строка с индексом `label` получает `font-weight: bold` и `background-color: #fff3cd`; при отсутствии `label` в индексе — `KeyError(f"Нет строки {label!r} в таблице")`.

- [ ] **Step 1: Написать падающие тесты**

В конец `tests/test_rent_report.py`, добавив `mark_row` в существующий импорт из `src.rent.report`:

```python
def test_mark_row_styles_only_named_row():
    frame = pd.DataFrame({"2025": [1.0, 2.0, 3.0]}, index=["a", "b", "c"])
    html = mark_row(frame, "b").to_html()
    assert html.count("background-color: #fff3cd") == frame.shape[1]


def test_mark_row_raises_on_missing_label():
    frame = pd.DataFrame({"2025": [1.0]}, index=["a"])
    with pytest.raises(KeyError, match="нет такого"):
        mark_row(frame, "нет такого")


def test_mark_row_on_empty_frame_raises_key_error():
    with pytest.raises(KeyError):
        mark_row(pd.DataFrame(), "b")
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -k mark_row -v`
Expected: FAIL — `ImportError: cannot import name 'mark_row'`.

- [ ] **Step 3: Реализовать `mark_row` в `src/rent/report.py`**

Сигнатура: `def mark_row(frame: pd.DataFrame, label: Any) -> Styler:`, импорт `from pandas.io.formats.style import Styler` — обычной строкой в блок импортов после `import pandas as pd`. Тело — `frame.style.apply(...)` с построчной функцией `_style(row)`, которая сравнивает `row.name == label` и возвращает список одинаковых CSS-строк длиной `len(row)`, а для остальных строк — пустые строки. Перед обёрткой — явная проверка `if label not in frame.index: raise KeyError(f"Нет строки {label!r} в таблице")`.

- [ ] **Step 4: Прогнать тесты**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -k mark_row -v`
Expected: 3 passed.

- [ ] **Step 5: Прогнать весь набор**

Run: `.\.venv\Scripts\python.exe -m pytest -q`
Expected: 188 passed (185 + 3).

- [ ] **Step 6: Коммит**

```bash
git add src/rent/report.py tests/test_rent_report.py
git commit -m "feat(rent): add mark_row to highlight a table row in the report"
```

### Task 2: Якоря разделов и шапка

**Files:**
- Modify: `notebooks/krasnoyarsk_rent.ipynb` (ячейки 0, 5, 18, 30, 37, 46, 52, 67, 72)
- Скрипт правки: `scratch/quiet_anchors.py` (не коммитится)

**Interfaces:**
- Consumes: ничего.
- Produces: восемь строк вида `> **На защите:** <текст>`; в ячейке 0 — абзац про свёрнутый код.

- [ ] **Step 1: Написать скрипт правки**

Скрипт читает `notebooks/krasnoyarsk_rent.ipynb` через `json`, в ячейках 5, 18, 30, 37, 46, 52, 67, 72 заменяет единственную строку, начинающуюся с `*На защите:`, на `> **На защите:** ` + остаток строки без обрамляющих `*`; в ячейку 0 вставляет абзац сразу после абзаца про нумерацию (`В приложении — качество данных и воспроизводимость. Нумерация сквозная: …`):

```
Код в тетради свёрнут: текст и результаты видны сразу, а ячейки с кодом раскрываются
командой «Expand All Code Cells» в палитре команд JupyterLab. В HTML-версии код виден
всегда — там его читают, а не показывают.
```

Запись — `json.dump(..., ensure_ascii=False, indent=1)` плюс завершающий перевод строки, как в исходном файле. Скрипт обязан упасть, если в какой-то из восьми ячеек подходящая строка не найдена ровно одна.

- [ ] **Step 2: Прогнать скрипт**

Run: `.\.venv\Scripts\python.exe scratch\quiet_anchors.py`
Expected: печатает 8 заменённых строк и 1 добавленный абзац.

- [ ] **Step 3: Проверить, что JSON валиден и правки точечные**

Run: `.\.venv\Scripts\python.exe -c "import json;nb=json.load(open('notebooks/krasnoyarsk_rent.ipynb',encoding='utf-8'));print(len(nb['cells']), sum('> **На защите:**' in ''.join(c['source']) for c in nb['cells']))"`
Expected: `102 8`.

Run: `git diff --stat notebooks/krasnoyarsk_rent.ipynb` и `git diff` — только 9 ячеек, выводы не тронуты.

- [ ] **Step 4: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb
git commit -m "docs(rent): turn the defence leads into visible anchors"
```

### Task 3: Выделенные строки в §6 и приложении А

**Files:**
- Modify: `notebooks/krasnoyarsk_rent.ipynb` (ячейки 47, 94)
- Скрипт правки: `scratch/quiet_rows.py` (не коммитится)

**Interfaces:**
- Consumes: `report.mark_row(frame, label)` из задачи 1.
- Produces: изменённых интерфейсов нет; меняются только два `display(...)`.

- [ ] **Step 1: Правка §6 — таблица роста по районам**

В ячейке 47 заменить `display(growth.to_frame("рост за период").round(3))` на `display(mark_row(growth.to_frame("рост за период").round(3), growth.idxmax()))` и добавить первой строкой после `from src.rent.aggregate import district_table` строку `from src.rent.report import mark_row`.

- [ ] **Step 2: Правка приложения А — сверка по группам**

В ячейке 94 перенести вычисление `leading = counts_last.idxmax()` выше двух `display(...)` и обернуть обе таблицы: `display(mark_row(group_medians.round(0), leading))` и `display(mark_row(group_counts.astype("Int64"), leading))`.

- [ ] **Step 3: Проверить, что правки доехали до файла**

Run: `.\.venv\Scripts\python.exe scratch\dump_cells.py 47 94`
Expected: в обеих ячейках виден вызов `mark_row`, других изменений в коде нет.

- [ ] **Step 4: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb
git commit -m "docs(rent): highlight the reference row in the district and group tables"
```

### Task 4: Прогон, метаданные, HTML

**Files:**
- Modify: `notebooks/krasnoyarsk_rent.ipynb`, `notebooks/krasnoyarsk_rent.html`
- Скрипт: `scratch/hide_code.py` (не коммитится), пробная тетрадь `scratch/meta_probe.ipynb` (не коммитится)

- [ ] **Step 1: Проверить, переживает ли метаданные прогон**

Создать `scratch/meta_probe.ipynb`: одна markdown-ячейка, одна code-ячейка `print(1)` с `metadata.jupyter.source_hidden = True`. Запустить `nbconvert --to notebook --execute --inplace scratch/meta_probe.ipynb` и прочитать JSON. Записать в отчёт задачи, сохранились ли метаданные, — это же поведение ожидается от основной тетради.

- [ ] **Step 2: Прогнать тетрадь целиком**

Run: `.\.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=1200 notebooks/krasnoyarsk_rent.ipynb`
Expected: предупреждения про alt-текст картинок; затем `python scratch/inspect_nb.py` печатает `cells: 102`, `types: {'markdown': 57, 'code': 45}`, `images: 6`, ни одной ячейки с `ERROR`.

- [ ] **Step 3: Проставить `source_hidden`**

`scratch/hide_code.py` читает JSON, у каждой code-ячейки ставит `metadata.setdefault("jupyter", {})["source_hidden"] = True`, пишет файл тем же `json.dump(..., ensure_ascii=False, indent=1)`. Markdown-ячеек не касается.

- [ ] **Step 4: Проверить метаданные и валидность файла**

Run:

```
.\.venv\Scripts\python.exe -c "import json, nbformat;nb=json.load(open('notebooks/krasnoyarsk_rent.ipynb',encoding='utf-8'));nbformat.validate(nbformat.read('notebooks/krasnoyarsk_rent.ipynb', as_version=4));code=[c for c in nb['cells'] if c['cell_type']=='code'];md=[c for c in nb['cells'] if c['cell_type']=='markdown'];print(sum(c['metadata'].get('jupyter',{}).get('source_hidden') is True for c in code), sum('jupyter' in c['metadata'] for c in md))"
```

Expected: `45 0`, без исключений валидации.

- [ ] **Step 5: Экспорт HTML**

Run: `.\.venv\Scripts\python.exe -m nbconvert --to html --output krasnoyarsk_rent.html notebooks/krasnoyarsk_rent.ipynb`
Expected: файл перезаписан.

- [ ] **Step 6: Проверить HTML**

Run:

```
.\.venv\Scripts\python.exe -c "h=open('notebooks/krasnoyarsk_rent.html',encoding='utf-8').read();print(h.count('jp-InputArea')>0, '#fff3cd' in h, h.count('<strong>На защите:</strong>'))"
```

Expected: `True True 8` — код виден, выделение строк доехало, все восемь якорей отрендерились жирным.

- [ ] **Step 7: Коммит**

```bash
git add notebooks/krasnoyarsk_rent.ipynb notebooks/krasnoyarsk_rent.html
git commit -m "docs(rent): open the notebook with code folded and re-export html"
```

## Проверка целиком

- [ ] `.\.venv\Scripts\python.exe -m pytest -q` — все тесты (188).
- [ ] `git status` — чисто, кроме `scratch/` и `.idea/`.
- [ ] В JupyterLab: файл открывается со свёрнутым кодом; «Expand All Code Cells» возвращает код; панель оглавления показывает 10 разделов и 2 приложения; строка Советского района и строка основной группы подсвечены.
