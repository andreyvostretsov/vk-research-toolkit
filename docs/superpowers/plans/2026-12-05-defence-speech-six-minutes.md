# Defence speech: six minutes with motives — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the ten-minute defence text into a six-minute one that adds the district-motives result, and rebuild its DOCX/PDF.

**Architecture:** The speech is data, not prose scattered through a renderer: `BLOCKS` moves into a pure-data module `docs/defence/speech_text.py` (no imports), and `build_speech.py` keeps only DOCX rendering. That split exists so tests can check the text under the repo `.venv`, which has no `python-docx`; only the build needs it. Tests pin five invariants: the total word budget, each block's own budget, timecodes, cue count, and every `§` reference resolving to a notebook heading with the right title.

**Tech Stack:** Python 3.11 (`.venv`) for tests; bundled runtime Python (has `python-docx` 1.2.0) for the build; LibreOffice Kit CLI for DOCX→PDF; pytest.

**Spec:** `docs/superpowers/specs/2026-12-05-defence-speech-six-minutes-design.md`

## Global Constraints

- Text in Russian, numbers spelled in words as in the current text (`шестнадцати с половиной тысяч`), never digits; timecodes stay digits `M:SS`.
- Only numbers that exist in `projects/krasnoyarsk_rent/data/rent/out/` artifacts may be cited. The new block's numbers: gap 19,8%, explained 25,7%, quiet_yard +13,8% (n=260), parking +11,1% (n=588), work_study +9,1% (n=334), free texts 29% of the sample.
- Every `§` reference in a cue must match a heading in `notebooks/krasnoyarsk_rent.ipynb`: `§8` → `## 8.`, `§3.1` → `### 3.1.` (the existing `§2.1`, `§2` forms are the same shape).
- Pace assumption: 135 words per minute. Total spoken words 770–815; timecodes start at `0:00`, run contiguously, end at `6:00`.
- Per-block word caps (tolerance ±10): Вступление 70, Данные 95, Рост ставки 110, Районы 95, За что платят 130, Что определяет ставку 120, Почему росли 105, Ограничения и вывод 85.
- No new dependencies. Commit messages use `docs(defence): …`.
- Dropped from the speech: seasonality, roomness-as-a-section, `метр дешевеет с площадью`, the separate template-features paragraph.

## Review Focus

- A percentage worded in the text that no artifact supports, or one whose wording flips its meaning (`объяснено 25,7%` is the share of the gap explained, not explained by the motives) — Task 3's checklist step walks every cited number back to its CSV row.
- A cue that names a section which does not actually show that exhibit; the test can only prove the section number exists, so Task 3's checklist step reads each cue against the notebook.
- Word budget met but one block unreadable at the podium (>150 words in one breath) — Task 2 caps each block.
- Dashes, `«»` and `ё` surviving into the PDF; Liberation Serif substitutes fine but the em dash can drop if the DOCX run encoding is wrong — Task 4 checks the PDF text extent, not just the signature.
- A rebuild that silently writes nothing because a viewer holds the DOCX/PDF open — Task 4 asserts fresh mtimes and non-zero sizes.

---

### Task 1: Split the speech text out of the renderer

**Files:**
- Create: `docs/defence/speech_text.py`
- Modify: `docs/defence/build_speech.py:1-11,295-367`

**Interfaces:**
- Consumes: nothing.
- Produces: `speech_text.BLOCKS: list[tuple]` (same shape as today: `("h", time, title, ref)`, `("p", text)`, `("show", text)`), `speech_text.TITLE: str`, `speech_text.SUBTITLE: str`, `speech_text.WPM: int = 135`, `speech_text.spoken_words(text: str) -> int` (counts words, not dashes; splits en-dash ranges).

- [ ] **Step 1: Move `BLOCKS` into `docs/defence/speech_text.py`**

The file holds a module docstring, `TITLE`, `SUBTITLE` (currently `"Текст доклада · десять минут · где что показать в тетради"`), `WPM = 135`, and `BLOCKS` — the list moved verbatim, no edits to any string.

- [ ] **Step 2: Point the renderer at the new module**

In `build_speech.py` replace the `BLOCKS = [...]` literal with `from docs.defence.speech_text import BLOCKS, SUBTITLE, TITLE, WPM`. Replace the hardcoded title/subtitle strings with `TITLE`/`SUBTITLE` and the final `print(...)` divisor `145` with `WPM`. Because the import is absolute, the module is now run as `-m docs.defence.build_speech` (cwd on `sys.path`), not as a file path.

- [ ] **Step 3: Verify the refactor changed nothing but the location**

Run:

```
& "C:\Users\holyy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" -c "import sys; sys.path.insert(0,'.'); from docs.defence import speech_text as s; print(sum(len(b[1].split()) for b in s.BLOCKS if b[0]=='p'), sum(1 for b in s.BLOCKS if b[0]=='show'))"
```

Expected: `1234 25` — the same totals measured before the split.

Run the build too, and confirm it still writes the DOCX:

```
& "C:\Users\holyy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" -m docs.defence.build_speech
```

Expected: `saved docs/defence/krasnoyarsk-rent-speech.docx; слов в речи: 1234; показов: 25; минут при 135 сл/мин: 9.1`

- [ ] **Step 4: Commit**

```bash
git add docs/defence/speech_text.py docs/defence/build_speech.py docs/defence/krasnoyarsk-rent-speech.docx
git commit -m "docs(defence): split the speech text from the docx renderer"
```

- [ ] **Step 5: Commit the spec and this plan**

```bash
git add docs/superpowers/specs/2026-12-05-defence-speech-six-minutes-design.md docs/superpowers/plans/2026-12-05-defence-speech-six-minutes.md
git commit -m "docs(defence): spec and plan for the six-minute speech"
```

### Task 2: Tests that pin the budget, the timing and the section references

**Files:**
- Create: `tests/test_defence_speech.py`
- Test: `tests/test_defence_speech.py`

**Interfaces:**
- Consumes: `docs.defence.speech_text.BLOCKS`, `.WPM`, `.TITLE`, `.SUBTITLE`.
- Produces: helpers `spoken()`, `timecodes()`, `notebook_headings()` — later tasks only run these tests.

- [ ] **Step 1: Write the failing tests**

```python
"""Инварианты текста доклада: бюджет слов, таймкоды, номера разделов."""
from __future__ import annotations

import json
import re
from pathlib import Path

from docs.defence.speech_text import BLOCKS, SUBTITLE, WPM, spoken_words

NOTEBOOK = Path("notebooks/krasnoyarsk_rent.ipynb")
BUDGET = {
    "Вступление": 70, "Данные": 95, "Рост ставки": 110, "Районы": 95,
    "За что платят": 130, "Что определяет ставку": 120,
    "Почему росли": 105, "Ограничения и вывод": 85,
}
TOLERANCE = 10
CUE_COUNT = 12


def spoken() -> dict[str, int]:
    """Слова по блокам: раздел -> число слов."""
    result: dict[str, int] = {}
    current = ""
    for block in BLOCKS:
        if block[0] == "h":
            current = block[2]
            result.setdefault(current, 0)
        elif block[0] == "p":
            result[current] += spoken_words(block[1])
    return result


def minutes(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def timecodes() -> list[tuple[int, int]]:
    pairs = []
    for block in BLOCKS:
        if block[0] == "h":
            start, end = block[1].split("–")
            pairs.append((_seconds(start), _seconds(end)))
    return pairs


def _seconds(stamp: str) -> int:
    left, right = stamp.split(":")
    return int(left) * 60 + int(right)


def test_total_budget_fits_six_minutes():
    total = sum(spoken().values())
    assert 770 <= total <= 815
    assert total / WPM <= 6.0


def test_each_block_fits_its_own_word_budget():
    counts = spoken()
    assert set(counts) == set(BUDGET)
    for title, cap in BUDGET.items():
        assert abs(counts[title] - cap) <= TOLERANCE, (title, counts[title])


def test_timecodes_are_contiguous_and_end_at_six_minutes():
    pairs = timecodes()
    assert pairs[0][0] == 0
    assert pairs[-1][1] == 360
    for (_, end), (start, _) in zip(pairs, pairs[1:]):
        assert end == start


def test_cue_count_is_twelve():
    assert sum(1 for block in BLOCKS if block[0] == "show") == CUE_COUNT


def test_heading_titles_and_cue_refs_match_the_notebook():
    headings = notebook_headings()
    for block in BLOCKS:
        if block[0] == "show":
            for ref in re.findall(r"§(\d+(?:\.\d+)?)", block[1]):
                assert ref in headings, (ref, block[1])
        elif block[0] == "h":
            ref, title = block_ref(block[3])
            assert headings[ref].startswith(title), (ref, title, headings[ref])


def block_ref(text: str) -> tuple[str, str]:
    """§8 «Сезонность» -> ('8', 'Сезонность')."""
    return re.search(r"§(\d+(?:\.\d+)?)", text).group(1), re.search(r"«(.+?)»", text).group(1)


def notebook_headings() -> dict[str, str]:
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    found: dict[str, str] = {}
    for cell in cells:
        if cell["cell_type"] != "markdown":
            continue
        for line in cell["source"]:
            match = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\. (.+)$", line.strip())
            if match:
                found[match.group(1)] = match.group(2).strip()
    return found
```

Two more tests belong in this file, added during the fix pass: `test_spoken_words_counts_words_not_dashes` (the word counter must ignore `—` and split en-dash ranges, or the budget is measured on punctuation) and `test_notebook_intro_lists_every_section` (the notebook's own table of contents must list every numbered heading; the stale TOC survived the first pass unnoticed).

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_defence_speech.py -q`
Expected: 5 failed — total budget (1234 > 815), per-block budgets (the old section titles are not the ones in `BUDGET`), timecodes (end at 600, not 360), cue count (25), and heading titles: `§8 «Сезонность»` resolves to notebook §9, `§9` to §10, `§10` to §11.

- [ ] **Step 3: Commit the red tests**

```bash
git add tests/test_defence_speech.py
git commit -m "test(defence): pin speech budget, timecodes and section references"
```

### Task 3: Rewrite the text to the six-minute budget

**Files:**
- Modify: `docs/defence/speech_text.py` (`BLOCKS`, `SUBTITLE`)

**Interfaces:**
- Consumes: nothing new.
- Produces: the eight blocks listed below, with these exact heading titles and timecodes.

- [ ] **Step 1: Replace `BLOCKS` with the eight blocks**

Headings, exactly: `("h", "0:00–0:31", "Вступление", "§1 «Что и зачем считаем»")`, `("h", "0:31–1:13", "Данные", "§2 «Данные и разбор постов»")`, `("h", "1:13–2:02", "Рост ставки", "§4 «Динамика ставки за пять лет»")`, `("h", "2:02–2:44", "Районы", "§6 «Районы города»")`, `("h", "2:44–3:42", "За что платят", "§8 «За что платят: мотивы районов»")`, `("h", "3:42–4:35", "Что определяет ставку", "§7 «Что определяет ставку»")`, `("h", "4:35–5:22", "Почему росли", "§10 «Почему цены росли: проверка объяснений»")`, `("h", "5:22–6:00", "Ограничения и вывод", "§11 «Ограничения» и «Выводы»")`.

Set `SUBTITLE = "Текст доклада · шесть минут · где что показать в тетради"`.

The twelve cues, in this order, with this § assignment:

1. `§1 — рамки и два вопроса к данным. Ничего не переключать.`
2. `§3.1 — воронка: 174 631 → 136 938 → 75 308. Ниже таблица аудита: 80% с ценой, 73% с площадью.`
3. `§4 — график медианной ставки. Назвать: 16 500 → 30 000, в 1,8 раза; метр 435 → 800.`
4. `§4 — ниже графика: индекс фиксированной корзины. Назвать: 16 000 → 30 000.`
5. `§6 — таблица по годам: районы в строках, годы в столбцах.`
6. `§6 — вторая таблица: рост от первого года к последнему. Подсвечен Свердловский, +87%.`
7. `§8 — тепловая карта: доли мотивов по районам.`
8. `§8 — таблица надбавок: тихий двор, парковка, «под работу».`
9. `§8 — последняя таблица: разрыв 19,8% и 25,7% объяснённого.`
10. `§7 — разложение 30,7 / 69,3 / 70,3 / 72,9, затем надбавка за комнату.`
11. `§10 — ипотека: 0,83 → 0,16 → −0,48.`
12. `§11, «Выводы» — короткий список. На вопрос о надёжности — приложение А «Качество данных».`

- [ ] **Step 2: Write the prose for each block, within its budget**

Required content per block, no more:

- **Вступление (70):** предмет — запрашиваемые цены из объявлений, не сделки; два вопроса — сколько выросло и почему по-разному внутри города; горизонт пять лет.
- **Данные (95):** 174 631 пост → 136 938 объявлений → 75 308 в выборке; половина потерь — граница предмета; дубли 21%; правила, качество измерено (80% цена, 73% площадь, ручная проверка 200 объявлений).
- **Рост ставки (110):** медиана 16 500 → 30 000, в 1,8 раза; метр 435 → 800; фиксированная корзина 16 000 → 30 000 — состав предложения на рост не влияет.
- **Районы (95):** семь районов, 2026: Центральный 32 тыс., Ленинский 23; разрыв 5 → 9 тыс. рублей при почти неизменной доле; быстрее всех Свердловский +87%, медленнее всех Ленинский +53%.
- **За что платят (130):** разрыв Свердловский — Ленинский за два года 19,8%; метраж и комнатность объясняют 25,7%, то есть три четверти разрыва — не в размерах квартиры; тихий двор +13,8% (260 объявлений), парковка +11,1% (588), близость к работе и учёбе +9,1% (334); оговорка — это слова из свободных текстов, 29% выборки, шаблонные объявления отсеяны.
- **Что определяет ставку (120):** месяц 31%, площадь +38 (вместе 69), комнаты +1, район +2,5; двушка, трёшка и четырёхкомнатная дороже однушки на 10, 17 и 26,5% (студия дешевле однушки на 1,5%); «без мебели» −15%, «без ремонта» −23 (146 объявлений); признаки-шаблоны дают +10 по выборке и +2 внутри группы — как факт не использую.
- **Почему росли (105):** аренда +76% с 2022, цены в крае +49; инфляция объясняет 65%, ещё 18% — рынок аренды; ипотека: 0,83 → 0,16 → −0,48 — канал не подтверждается; ввод жилья рос вместе с арендой — тоже нет; остаётся спрос, но его моими рядами не проверить.
- **Ограничения и вывод (85):** запрашиваемые цены, выжившие объявления, медианы групп различаются на 51%, одна группа даёт около 70%; вывод — рост в 1,8 раза это цены, а не состав; разрыв в рублях вырос и на три четверти не объясняется квартирой; инфляция объясняет большую часть роста; следующий шаг — спрос.

- [ ] **Step 3: Run the tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_defence_speech.py -q`
Expected: 5 passed.

- [ ] **Step 4: Walk every cited number back to its artifact**

Checklist, reading the CSVs in `projects/krasnoyarsk_rent/data/rent/out/`: `motive_effects.csv` (13,8 / 11,1 / 9,1 and their n), `rent_gap.csv` (19,8 and 25,7), `motives_quality.json` (29% free texts), and for the older numbers `README.md` in that directory. Any number whose row you cannot find comes out of the speech.

- [ ] **Step 5: Read each cue against the notebook**

Open `notebooks/krasnoyarsk_rent.ipynb`, find each §, and confirm the exhibit named in the cue is in it. Fix the cue wording, not the notebook, if they disagree.

- [ ] **Step 6: Commit**

```bash
git add docs/defence/speech_text.py
git commit -m "docs(defence): six-minute speech with the district-motives result"
```

### Task 4: Rebuild the DOCX and PDF under one name

**Files:**
- Modify: `docs/defence/krasnoyarsk-rent-speech.docx` (regenerated), `docs/defence/krasnoyarsk-rent-speech.pdf` (regenerated)
- Delete: `docs/defence/krasnoyarsk-rent-speech-v2.pdf`

**Interfaces:**
- Consumes: `speech_text.BLOCKS` through the renderer.
- Produces: one DOCX and one PDF, both six minutes, no `-v2` file left.

- [ ] **Step 1: Rebuild the DOCX**

```
& "C:\Users\holyy\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" -m docs.defence.build_speech
```

Expected: `слов в речи: 7xx` with `минут при 135 сл/мин: 5.9`–`6.0` and `показов: 12`.

- [ ] **Step 2: Export the PDF**

```
& "C:\Users\holyy\AppData\Local\Programs\DeepSeek Harness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe" "C:\Users\holyy\AppData\Local\Programs\DeepSeek Harness\resources\app.asar.unpacked\dsh\node_modules\@deepseek-ai\libreoffice-kit\lib\cli.js" convert --input docs\defence\krasnoyarsk-rent-speech.docx --output docs\defence\krasnoyarsk-rent-speech.pdf
```

- [ ] **Step 3: Remove the stale `-v2.pdf` and verify both artifacts are fresh**

```bash
git rm docs/defence/krasnoyarsk-rent-speech-v2.pdf
```

Then confirm the PDF starts with `%PDF-`, is larger than 100 KB, and that both files' `LastWriteTime` is today's, not the old 10:19 stamp.

- [ ] **Step 4: Look at the PDF**

Load the `office-render` skill, render page 1 of `docs/defence/krasnoyarsk-rent-speech.pdf` to `scratch/speech_p1.png`, and read it: the title, the orange timecodes, the blue `▸` cues and the em dashes must all be there, and no block may be split across a page break.

- [ ] **Step 5: Commit**

```bash
git add docs/defence/krasnoyarsk-rent-speech.docx docs/defence/krasnoyarsk-rent-speech.pdf docs/defence/krasnoyarsk-rent-speech-v2.pdf
git commit -m "docs(defence): rebuild the six-minute speech as docx and pdf under one name"
```
