# Мотивы района: реализация

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Добавить в `krasnoyarsk_rent` разметку мотивов объявлений, доли по районам, надбавки за мотивы и разложение разрыва между районами, с разделом в тетради и артефактами в `out/`.

**Architecture:** Расчёты живут в `src/rent/` четырьмя новыми модулями (`motives`, `diffwords`, `decompose`, `agreement`) и одним расширением (`hedonic`), тетрадь вызывает библиотеку и показывает таблицы. Шаблонные публикации отделяются флагом `text_kind`, полярность считается отдельно, разрыв раскладывается по Оахаки—Блайндеру с бутстрэпом по месяцам.

**Tech Stack:** Python 3.11, pandas 3.1, numpy, matplotlib, scikit-learn (каппа), pytest. Новых зависимостей нет.

**Spec:** `docs/superpowers/specs/2026-12-05-rent-district-motives-design.md`

## Global Constraints

- Запускать всё только через `.venv\Scripts\python.exe` (в системном Python нет scikit-learn).
- Новых зависимостей не добавлять; statsmodels не использовать — OLS считается через `numpy.linalg.lstsq`, как в `src/rent/hedonic.py`.
- Расчёты — в `src/rent/`, тетрадь только вызывает функции; аннотации типов, русские докстринги, стиль существующих модулей.
- Регулярки компилируются на уровне модуля, текст нормализуется: нижний регистр, `ё` → `е`, схлопнутые пробелы.
- Каждый артефакт пишется в `projects/krasnoyarsk_rent/data/rent/out/`; имена файлов фиксированы планом.
- Пороги из спеки: 300 объявлений на район, 1000 на район в разложении, каппа 0,6, 22 008 свободных текстов ≥ 20 000, 2 000 бутстрэп-повторов.
- Коммит после каждой задачи, сообщение в стиле `feat(rent): ...`.

## Review Focus

- «Сдаётся только без животных» — ограничение, а не удобство; не должно попасть в долю `offer`.
- Портал `besposrednika_krsk` пишет только `Цена:` и `Адрес:` — правило «≥3 маркера» его не ловит, обязателен каркас `Сдам без посредников`/ссылка на сайт.
- Район с числом свободных объявлений меньше 300 — помечается, а не печатается как обычный; в разложение не идёт.
- Пустой или NaN текст — пустой список хитов, без исключения.
- Словари дифф-лексики без общих слов — не делить на ноль, вернуть пустую таблицу.

---

### Task 1: Флаг формата текста

**Files:**
- Create: `src/rent/motives.py`
- Test: `tests/test_rent_motives.py`

**Interfaces:**
- Produces: `FORM_MARKERS: tuple[str, ...]`, `SITE_SCAFFOLD: tuple[str, ...]`, `normalize(text: object) -> str`, `text_kind(text: object) -> str` (возвращает `"template"` или `"free"`), `FREE`, `TEMPLATE` (константы строк).

- [ ] **Step 1: Написать падающий тест**

```python
from src.rent.motives import FREE, TEMPLATE, text_kind


def test_portal_form_with_two_markers_is_template():
    post = "Сдам без посредников: 1-комнатная квартира, 32.2м² Цена: 24000 Адрес: Красноярск, Советский р-н"
    assert text_kind(post) == TEMPLATE


def test_three_field_markers_without_scaffold_is_template():
    post = "Район: Советский ☎ Звоните, WhatsApp 8-923-000-00-00"
    assert text_kind(post) == TEMPLATE


def test_human_written_ad_is_free():
    post = "Сдам однушку на Тельмана, 35 квадратов, 28 тысяч, рядом остановка и школа"
    assert text_kind(post) == FREE


def test_empty_text_is_free():
    assert text_kind("") == FREE
    assert text_kind(None) == FREE
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_motives.py -v`
Expected: FAIL — `ModuleNotFoundError: src.rent.motives`.

- [ ] **Step 3: Реализовать `src/rent/motives.py`**

Модуль: докстринг «Мотивы из текста объявления: разметка, полярность, флаг формата». `FORM_MARKERS = ("район:", "цена:", "адрес:", "площадь:", "☎", "whatsapp")`, `SITE_SCAFFOLD = ("сдам без посредников", "bezposrednikov")`. `normalize` приводит к нижнему регистру, заменяет `ё` → `е`, схлопывает пробелы через `" ".join(str(text or "").split())`. `text_kind` возвращает `TEMPLATE`, если найдён любой элемент `SITE_SCAFFOLD` или не меньше трёх `FORM_MARKERS`.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_motives.py -v`
Expected: PASS, 4 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/motives.py tests/test_rent_motives.py
git commit -m "feat(rent): flag template posts by site scaffold and form markers"
```

---

### Task 2: Разметка мотивов и полярность

**Files:**
- Modify: `src/rent/motives.py`
- Test: `tests/test_rent_motives.py`

**Interfaces:**
- Consumes: `normalize`.
- Produces: `MotiveHit` (frozen dataclass: `code: str`, `polarity: str`, `start: int`, `end: int`), `OFFER`, `RESTRICTION`, `MOTIVES: dict[str, tuple[str, ...]]` (12 кодов), `NEGATIONS: tuple[str, ...]`, `extract_motives(text: object) -> list[MotiveHit]`, `add_motives_column(frame: pd.DataFrame, text_column: str = "text") -> pd.DataFrame` (колонка `motives` — список `MotiveHit`).

- [ ] **Step 1: Написать падающий тест**

```python
from src.rent.motives import OFFER, RESTRICTION, extract_motives


def codes(hits):
    return {(hit.code, hit.polarity) for hit in hits}


def test_pets_offer_and_restriction_are_distinct():
    assert ("pets", OFFER) in codes(extract_motives("Можно с животными, доплата 1000"))
    assert ("pets", RESTRICTION) in codes(extract_motives("Сдаётся только без животных"))


def test_restriction_applies_to_both_nouns():
    hits = codes(extract_motives("Только семейной паре без детей и животных"))
    assert ("pets", RESTRICTION) in hits


def test_no_deposit_is_an_offer():
    assert ("no_deposit", OFFER) in codes(extract_motives("Сдам без залога и без комиссии"))


def test_renovation_needed_is_a_restriction():
    assert ("renovation", RESTRICTION) in codes(extract_motives("Квартира требует ремонта"))


def test_plain_renovation_is_an_offer():
    assert ("renovation", OFFER) in codes(extract_motives("Сделан хороший ремонт"))


def test_empty_text_has_no_hits():
    assert extract_motives("") == []
    assert extract_motives(None) == []


def test_school_and_park_are_codes():
    hits = codes(extract_motives("Рядом школа №10 и парк, остановка под окнами"))
    assert ("school", OFFER) in hits
    assert ("park", OFFER) in hits
    assert ("transport", OFFER) in hits
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_motives.py -v`
Expected: FAIL — `ImportError: cannot import name 'OFFER'`.

- [ ] **Step 3: Реализовать разметку**

Коды и паттерны (все в нижнем регистре, `ё` → `е`): `school` — `школ`, `садик`, `детский сад`, `гимнази`, `лицей`; `park` — `парк`, `сквер`, `набережн`, `лес`, `рощ`, `озер`; `transport` — `остановк`, `автобус`, `трамва`, `троллейбус`, `метро`, `транспорт`, `до центра`; `parking` — `парковк`, `паркинг`, `машиномест`, `гараж`, `стоянк`; `pets` — `животн`, `кошк`, `собак`, `питомц`; `furniture` — `мебел`, `диван`, `шкаф`, `кроват`, `стиральн`, `холодильник`, `посудомоеч`; `renovation` — `ремонт`, `новострой`, `новый дом`, `никто не жил`, `свеж`; `infrastructure` — `магазин`, `тц`, `аптек`, `поликлиник`, `больниц`, `фитнес`, `спортзал`; `quiet_yard` — `тихий двор`, `закрытый двор`, `уютный двор`, `большой двор`; `balcony` — `балкон`, `лоджи`; `work_study` — `рядом работ`, `близко к работ`, `университет`, `сфу`, `сибгу`, `институт`, `техникум`; `no_deposit` — `без залог`, `без комисси`, `без депозит`.

`NEGATIONS = ("без", "не", "нет", "запрещ", "нельзя", "требу")`. Полярность: берётся окно трёх токенов слева от начала совпадения; если в окне есть отрицание — `RESTRICTION`, иначе `OFFER`. Для кода `no_deposit` полярность всегда `OFFER` (его смысл и есть отрицание). Токены — результат `re.findall(r"[а-яёa-z]+", window)`. Хиты одного кода и полярности не дублируются (множество по `(code, polarity)`, первый `start`).

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_motives.py -v`
Expected: PASS, 11 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/motives.py tests/test_rent_motives.py
git commit -m "feat(rent): extract motive hits with offer/restriction polarity"
```

---

### Task 3: Доли мотивов по районам

**Files:**
- Modify: `src/rent/motives.py`
- Test: `tests/test_rent_motives.py`

**Interfaces:**
- Consumes: `add_motives_column`, `MotiveHit`, `OFFER`.
- Produces: `wilson_interval(hits: int, total: int, z: float = 1.96) -> tuple[float, float]`, `MOTIVE_COLUMNS = ["code", "n_ads", "n_hits", "share", "lo", "hi", "thin"]` (к этим колонкам добавляются колонки группировки), `motive_shares(frame: pd.DataFrame, by: str | Sequence[str] = "district", polarity: str = OFFER, kind: str | None = FREE, min_n: int = 300) -> pd.DataFrame`, `motive_matrix(shares: pd.DataFrame, by: str = "district") -> pd.DataFrame`, `motive_index(shares: pd.DataFrame, by: str = "district") -> pd.DataFrame` (доля в группе, делённая на долю по городу, колонка `index`).

- [ ] **Step 1: Написать падающий тест**

```python
import pandas as pd

from src.rent.motives import FREE, TEMPLATE, motive_matrix, motive_shares, wilson_interval


def frame():
    return pd.DataFrame(
        {
            "district": ["А", "А", "Б", "Б"],
            "text": [
                "рядом школа и парк",
                "рядом школа, без животных",
                "тихий двор",
                "сдам без посредников Цена: 20000 Адрес: Мира",
            ],
        }
    )


def test_wilson_interval_bounds():
    lo, hi = wilson_interval(5, 10)
    assert 0.2 < lo < 0.5
    assert 0.5 < hi < 0.8
    assert wilson_interval(0, 0) == (0.0, 0.0)


def test_shares_use_free_texts_only():
    shares = motive_shares(frame(), min_n=1)
    letters = set(shares["district"])
    assert letters == {"А", "Б"}
    a = shares[(shares["district"] == "А") & (shares["code"] == "school")].iloc[0]
    assert a["n_ads"] == 2
    assert a["n_hits"] == 2
    assert a["share"] == 1.0


def test_thin_district_is_marked():
    shares = motive_shares(frame(), min_n=3)
    assert shares["thin"].all()


def test_matrix_is_district_by_code():
    matrix = motive_matrix(motive_shares(frame(), min_n=1))
    assert list(matrix.index) == ["А", "Б"]
    assert "school" in matrix.columns


def test_index_compares_district_with_city():
    index = motive_index(motive_shares(frame(), min_n=1))
    values = index[index["code"] == "school"].set_index("district")["index"]
    assert values["А"] == 1.0  # школа есть во всех объявлениях А и города
    assert values["Б"] > 0
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_motives.py -v`
Expected: FAIL — `ImportError: cannot import name 'motive_shares'`.

- [ ] **Step 3: Реализовать**

`wilson_interval`: центр `p = hits / total`, знаменатель `1 + z²/n`, границы по стандартной формуле Уилсона; при `total == 0` вернуть `(0.0, 0.0)`. `motive_shares` копирует кадр, при `kind == FREE` оставляет строки с `text_kind(row["text"]) == FREE`, группирует по `by` (строка или список), для каждого кода считает число объявлений с хитом нужной полярности (`n_hits`), знаменатель — все объявления среза (`n_ads`), собирает `share`, `lo`, `hi`, `thin` (`n_ads < min_n`), сортирует по колонкам группировки и `code`. `motive_matrix` — `pivot(index=by, columns="code", values="share")` с `fillna(0.0)`. `motive_index` — доля кода в группе, делённая на долю кода во всей выборке, `NaN` при нуле в знаменателе.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_motives.py -v`
Expected: PASS, 15 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/motives.py tests/test_rent_motives.py
git commit -m "feat(rent): motive shares by district with Wilson intervals"
```

---

### Task 4: Дифференциальная лексика

**Files:**
- Create: `src/rent/diffwords.py`
- Test: `tests/test_rent_diffwords.py`

**Interfaces:**
- Produces: `DIFF_COLUMNS = ["group", "phrase", "log_odds", "z", "count_in", "count_out"]`, `differential_phrases(frame: pd.DataFrame, group_column: str = "district", target: str = "Свердловский", text_column: str = "text", ngram: tuple[int, int] = (2, 3), min_count: int = 20, limit: int = 50) -> pd.DataFrame`.

- [ ] **Step 1: Написать падающий тест**

```python
import pandas as pd

from src.rent.diffwords import differential_phrases


def corpus():
    texts = []
    for _ in range(40):
        texts.append(("А", "рядом школа и тихий двор"))
    for _ in range(40):
        texts.append(("Б", "рядом парковка и новый дом"))
    return pd.DataFrame(texts, columns=["district", "text"])


def test_planted_phrase_is_top_for_target():
    table = differential_phrases(corpus(), target="А", min_count=10)
    assert list(table.columns) == ["group", "phrase", "log_odds", "z", "count_in", "count_out"]
    assert table.iloc[0]["phrase"] in {"тихий двор", "рядом школа"}
    assert table["log_odds"].iloc[0] > 0


def test_empty_corpus_returns_empty_frame():
    empty = pd.DataFrame(columns=["district", "text"])
    assert differential_phrases(empty, target="А").empty
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_diffwords.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Реализовать лог-отношение шансов**

Считать n-граммы (2–3 слова) по документам целевой группы и остальных; частоты `y_in`, `y_out`; априорное распределение Дирихле `alpha = y_total * n_total / (n_total + 1)` по формуле Monroe et al. (2018): `log_odds = log((y_in + alpha) / (n_in + alpha_0 - y_in - alpha)) - log((y_out + alpha) / (n_out + alpha_0 - y_out - alpha))`, где `n_in`, `n_out` — общее число токенов в группе и вне её, `alpha_0` — сумма `alpha` по словарю; `z = log_odds / sqrt(1 / (y_in + alpha) + 1 / (y_out + alpha))`. Оставить фразы с `y_in + y_out >= min_count`, отсортировать по `log_odds` по убыванию, вернуть `limit` строк с колонкой `group = target`. При пустом кадре или пустом словаре — пустая таблица с `DIFF_COLUMNS`.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_diffwords.py -v`
Expected: PASS, 2 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/diffwords.py tests/test_rent_diffwords.py
git commit -m "feat(rent): differential phrases with Dirichlet log-odds"
```

---

### Task 5: Надбавки за мотивы

**Files:**
- Modify: `src/rent/hedonic.py`
- Test: `tests/test_rent_hedonic.py`

**Interfaces:**
- Consumes: `analysis_sample`, `_controls`, `_fit`, `add_features`; `add_motives_column`, `OFFER` из `src.rent.motives`.
- Produces: `MOTIVE_EFFECT_COLUMNS = ["code", "effect_pct", "lo_pct", "hi_pct", "n", "share", "thin"]`, `motive_effects(ads: pd.DataFrame, codes: Sequence[str] | None = None) -> pd.DataFrame`.

- [ ] **Step 1: Написать падающий тест**

```python
import numpy as np
import pandas as pd

from src.rent.hedonic import motive_effects


def synthetic():
    rng = np.random.default_rng(7)
    rows = []
    for month in ("2025-01", "2025-02"):
        for district in ("А", "Б"):
            for parking in (False, True):
                for _ in range(60):
                    area = rng.uniform(30, 60)
                    price = 20000 * (area / 40) * (1.15 if parking else 1.0) * (1.05 if district == "А" else 1.0)
                    rows.append(
                        {
                            "month": month,
                            "district": district,
                            "rooms": 1,
                            "area_m2": area,
                            "price_rub": price * rng.uniform(0.97, 1.03),
                            "segment": "apartment",
                            "text": "парковка во дворе" if parking else "тихий двор",
                        }
                    )
    return pd.DataFrame(rows)


def test_parking_premium_is_recovered():
    table = motive_effects(synthetic(), codes=["parking"])
    row = table.iloc[0]
    assert row["n"] == 120
    assert 10 < row["effect_pct"] < 20
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_hedonic.py -v`
Expected: FAIL — `ImportError: cannot import name 'motive_effects'`.

- [ ] **Step 3: Реализовать**

`motive_effects` берёт `analysis_sample(ads)`, добавляет мотивы через `add_motives_column`, строит булевы колонки по кодам (полярность `OFFER`) и для каждого кода оценивает регрессию `log(price)` на `_controls(frame)` плюс колонка кода, как в `effect_table`. Возвращает проценты `(exp(beta) - 1) * 100` и интервалы по HC1-ошибке; `thin` — `True` при `n < 200`.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_hedonic.py -v`
Expected: PASS, все тесты файла.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/hedonic.py tests/test_rent_hedonic.py
git commit -m "feat(rent): premium for motive codes with the same controls"
```

---

### Task 6: Разложение разрыва

**Files:**
- Create: `src/rent/decompose.py`
- Test: `tests/test_rent_decompose.py`

**Interfaces:**
- Consumes: `analysis_sample`, `_fit`.
- Produces: `GAP_COLUMNS = ["pair", "window", "gap_pct", "explained_pct", "lo_pct", "hi_pct", "n_a", "n_b"]`, `decompose_gap(ads: pd.DataFrame, district_a: str, district_b: str, window: tuple[str, str] | None = None, boot: int = 2000, seed: int = 20261205) -> pd.DataFrame`.

- [ ] **Step 1: Написать падающий тест**

```python
import numpy as np
import pandas as pd

from src.rent.decompose import decompose_gap


def synthetic():
    rng = np.random.default_rng(11)
    rows = []
    for month in (f"2025-{m:02d}" for m in range(1, 7)):
        for district, size, base in (("А", 34, 1.20), ("Б", 44, 1.00)):
            for _ in range(120):
                area = rng.normal(size, 5)
                price = 22000 * (area / 40) * base
                rows.append(
                    {
                        "month": month,
                        "district": district,
                        "rooms": 1,
                        "area_m2": area,
                        "price_rub": price,
                        "segment": "apartment",
                        "text": "квартира",
                    }
                )
    return pd.DataFrame(rows)


def test_whole_gap_is_unexplained_when_only_size_differs_by_constant():
    table = decompose_gap(synthetic(), "А", "Б", boot=50)
    row = table.iloc[0]
    assert row["n_a"] == 720 and row["n_b"] == 720
    assert row["gap_pct"] > 0
    assert abs(row["explained_pct"]) < 5
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_decompose.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Реализовать**

Выборка — `analysis_sample(ads)`, фильтр по двум районам и окну `window` (по `month`, включительно). Признаки: `log_area` и дамми комнат (`rooms` клипнуть сверху 4). Внутрирайонные регрессии `log(price)` на признаки и объединённая модель с дамми района; `β*` — коэффициенты объединённой модели без свободного члена и без дамми района. `Δ = x̄_A - x̄_B`, `explained = Δ · β*`, `total = x̄_A·β_A - x̄_B·β_B` (в лог-пунктах), `explained_pct = explained / total * 100`. Бутстрэп: 2 000 повторов с выбором месяцев с возвращением (кластер по `month`), пересчёт `explained_pct`; 2,5% и 97,5% квантили. Пара с числом наблюдений меньше 1 000 в строку не попадает.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_decompose.py -v`
Expected: PASS, 1 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/decompose.py tests/test_rent_decompose.py
git commit -m "feat(rent): Oaxaca decomposition of the district gap with month bootstrap"
```

---

### Task 7: Согласие кодировщиков и выборка для проверки

**Files:**
- Create: `src/rent/agreement.py`
- Create: `scripts/code_motives_sample.py`
- Test: `tests/test_rent_agreement.py`

**Interfaces:**
- Produces: `kappa_table(annotations_a: pd.DataFrame, annotations_b: pd.DataFrame, codes: Sequence[str]) -> pd.DataFrame` с колонками `["code", "n", "agreement", "kappa"]`; `sample_for_coding(ads: pd.DataFrame, size: int = 200, seed: int = 20261205) -> pd.DataFrame` (стратификация по району и году, только свободные тексты, колонки `post_id, district, month, text` плюс булевы `model_<code>` для каждого кода); `write_codebook(path, codes) -> Path`.

- [ ] **Step 1: Написать падающий тест**

```python
import pandas as pd

from src.rent.agreement import kappa_table, sample_for_coding


def test_kappa_is_one_for_identical_annotations():
    a = pd.DataFrame({"post_id": [1, 2, 3], "pets": [1, 0, 1]})
    b = a.copy()
    table = kappa_table(a, b, ["pets"])
    assert table.iloc[0]["kappa"] == 1.0
    assert table.iloc[0]["agreement"] == 1.0


def test_kappa_drops_for_disagreement():
    a = pd.DataFrame({"post_id": [1, 2, 3, 4], "pets": [1, 1, 0, 0]})
    b = pd.DataFrame({"post_id": [1, 2, 3, 4], "pets": [0, 0, 1, 1]})
    assert kappa_table(a, b, ["pets"]).iloc[0]["kappa"] < 0.1


def test_sample_is_reproducible_and_free_only():
    frame = pd.DataFrame(
        {
            "post_id": range(8),
            "district": ["А"] * 4 + ["Б"] * 4,
            "month": ["2025-01"] * 8,
            "text": ["рядом школа", "рядом парк", "тихий двор", "балкон"] * 2,
        }
    )
    first = sample_for_coding(frame, size=4, seed=1)
    second = sample_for_coding(frame, size=4, seed=1)
    assert first["post_id"].tolist() == second["post_id"].tolist()
    assert len(first) == 4
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_agreement.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Реализовать**

`kappa_table` сливает по `post_id`, по каждому коду считает долю совпадений и `cohen_kappa_score` из `sklearn.metrics` (при одном классе вернуть `0.0`). `sample_for_coding` фильтрует `text_kind == FREE`, группирует по `district` и году (`month[:4]`), берёт долю пропорционально размеру с минимумом 1 на страту, `random_state=seed`, возвращает колонки `post_id, district, month, text`, булевы `model_<code>` (сработал ли словарь на этом тексте) и пустые колонки кодов (`pd.NA`) — их заполняет кодировщик. `write_codebook` пишет markdown: код, определение, примеры «да» и правило полярности — из `MOTIVES`.

Скрипт `scripts/code_motives_sample.py`: читает `ads_clean.csv`, вызывает `sample_for_coding`, пишет `out/motives_coding_sample.csv` и `out/motives_codebook.md`, печатает размеры страт.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_agreement.py -v`
Expected: PASS, 3 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/agreement.py scripts/code_motives_sample.py tests/test_rent_agreement.py
git commit -m "feat(rent): coding sample, codebook export and kappa agreement"
```

---

### Task 8: Артефакты и рисунок

**Files:**
- Modify: `src/rent/report.py`
- Test: `tests/test_rent_report.py`

**Interfaces:**
- Consumes: `motive_shares`, `motive_matrix`, `text_kind`, `motive_effects`, `decompose_gap`.
- Produces: `motives_figure(matrix: pd.DataFrame) -> plt.Figure`, `write_motive_artifacts(ads: pd.DataFrame, out_dir: Path | str) -> dict[str, Path]` (ключи `motives_district`, `motives_year`, `motives_matrix`, `motive_effects`, `gap`, `figure`, `quality`).

- [ ] **Step 1: Написать падающий тест**

```python
import pandas as pd

from src.rent.report import write_motive_artifacts


def frame():
    rows = []
    for district in ("А", "Б"):
        for month in ("2021-05", "2025-05"):
            for _ in range(5):
                rows.append(
                    {
                        "district": district,
                        "month": month,
                        "text": "рядом школа и парк",
                        "price_rub": 25000.0,
                        "area_m2": 40.0,
                        "rooms": 1,
                        "segment": "apartment",
                    }
                )
    return pd.DataFrame(rows)


def test_artifacts_are_written(tmp_path):
    paths = write_motive_artifacts(frame(), tmp_path)
    for key in ("motives_district", "motives_year", "motives_matrix", "quality", "figure"):
        assert paths[key].exists(), key
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -v`
Expected: FAIL — `ImportError: cannot import name 'write_motive_artifacts'`.

- [ ] **Step 3: Реализовать**

`motives_figure` — горизонтальная тепловая карта `matrix` (`imshow`, подписи кодов и районов, цветовая шкала долей). `write_motive_artifacts` считает `motive_shares(..., by="district")` и `motive_shares(..., by=("district", "period"))`, где `period` — двухлетнее окно из `month` (2021–2022, 2023–2024, 2025–2026), пишет `rent_motives_district.csv`, `rent_motives_year.csv`, `rent_motives_matrix.csv`, `motive_effects.csv`, `rent_gap.csv`, `rent_motives.png`, `motives_quality.json` (число свободных текстов, число кодов, коды с `n < 300`, доля шаблонных текстов, доля текстов с неоднозначной полярностью — больше одной полярности у одного кода).

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -v`
Expected: PASS, все тесты файла.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/report.py tests/test_rent_report.py
git commit -m "feat(rent): write motive artifacts and the district heat map"
```

---

### Task 9: CLI

**Files:**
- Modify: `src/rent/cli.py`
- Test: `tests/test_rent_cli.py`

**Interfaces:**
- Produces: подкоманда `motives` в `rent` (`rent motives --config ...`), вызов `write_motive_artifacts`, печать сводки; в `report` — вызов шага мотивов после записи таблиц.

- [ ] **Step 1: Написать падающий тест**

```python
from src.rent import cli


def test_motives_command_is_registered():
    parser = cli.build_parser()
    action = next(a for a in parser._actions if getattr(a, "choices", None) and "rent" in a.choices)
    rent_parser = action.choices["rent"]
    sub = next(a for a in rent_parser._actions if getattr(a, "choices", None))
    assert "motives" in sub.choices
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_cli.py::test_motives_command_is_registered -v`
Expected: FAIL — нет `build_parser` либо нет команды.

- [ ] **Step 3: Реализовать**

Вынести построение парсера в `build_parser() -> argparse.ArgumentParser` (сейчас оно внутри `main`), добавить `motives` с аргументом `--config` по умолчанию `projects/krasnoyarsk_rent/rent.yaml`, обработчик читает `ads_clean.csv` через `load_ads`, вызывает `write_motive_artifacts` и печатает число свободных текстов и число кодов.

- [ ] **Step 4: Убедиться, что проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_cli.py -v`
Expected: PASS.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/cli.py tests/test_rent_cli.py
git commit -m "feat(rent): add the motives command and wire it into report"
```

---

### Task 10: Прогон на данных и проверки

**Files:**
- Modify: `src/rent/report.py` (только `write_readme`)
- Test: `tests/test_rent_report.py`

**Interfaces:**
- Consumes: `write_motive_artifacts`.
- Produces: `motives_quality.json` с фактическими числами; `README.md` в `out/` перечисляет новые артефакты.

- [ ] **Step 1: Написать падающий тест**

```python
from src.rent.report import write_readme


def test_readme_lists_motive_artifacts(tmp_path):
    path = write_readme(tmp_path, {"posts_total": 1, "ads_total": 1}, None)
    text = path.read_text(encoding="utf-8")
    assert "rent_motives_district.csv" in text
    assert "rent_gap.csv" in text
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_report.py::test_readme_lists_motive_artifacts -v`
Expected: FAIL.

- [ ] **Step 3: Дописать строки артефактов в `write_readme`**

Список файлов: `rent_motives_district.csv`, `rent_motives_year.csv`, `rent_motives_matrix.csv`, `motive_effects.csv`, `rent_gap.csv`, `rent_motives.png`, `motives_quality.json`.

- [ ] **Step 4: Убедиться, что тест проходит**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_report.py -v`
Expected: PASS.

- [ ] **Step 5: Прогнать на реальных данных**

```bash
.venv\Scripts\python.exe -m src.rent.cli motives
.venv\Scripts\python.exe -m src.rent.cli report
```

Ожидается: `motives_quality.json` с числом свободных текстов около 22 008, таблицы по 7 районам, `rent_gap.csv` с парой Свердловский—Ленинский, разрыв 19–22% за последние 12 месяцев и объяснённая доля ниже 40%.

- [ ] **Step 6: Коммит**

```bash
git add src/rent/report.py tests/test_rent_report.py
git commit -m "feat(rent): document motive artifacts in the output readme"
```

---

### Task 11: Раздел в тетради

**Files:**
- Modify: `notebooks/krasnoyarsk_rent.ipynb`
- Test: исполнение тетради без ошибок

**Interfaces:**
- Consumes: готовые CSV из `out/`.

- [ ] **Step 1: Добавить ячейки**

После блока о признаках (§7) и до сезонности: markdown-заголовок «За что платят и чем районы отличаются», ячейка с `motive_matrix` из `rent_motives_matrix.csv` (Styler с `mark_row` для Свердловского), ячейка с `motive_effects.csv` (топ-6 кодов), ячейка с `rent_gap.csv`, рисунок `rent_motives.png`, 4 абзаца текста: что такое мотив в объявлении, почему арендодатель ≠ жилец, чем районы отличаются, сколько разрыва объясняет состав.

- [ ] **Step 2: Исполнить тетрадь**

Run: `.venv\Scripts\python.exe -m nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=1200 notebooks/krasnoyarsk_rent.ipynb`
Expected: 0 ошибок, 7 изображений, число ячеек 108–112.

- [ ] **Step 3: Проверить вывод**

Run: `.venv\Scripts\python.exe -m pytest -q`
Expected: все тесты проходят (около 200).

- [ ] **Step 4: Экспорт HTML и коммит**

```bash
.venv\Scripts\python.exe -m nbconvert --to html --output krasnoyarsk_rent.html notebooks/krasnoyarsk_rent.ipynb
git add notebooks/krasnoyarsk_rent.ipynb notebooks/krasnoyarsk_rent.html
git commit -m "docs(rent): add the district motive section to the notebook"
```

---

### Task 12: Ручная проверка словаря

**Files:**
- Modify: `src/rent/agreement.py`
- Create: `scripts/score_motives_validation.py`
- Test: `tests/test_rent_agreement.py`
- Produces: `out/motives_validation.json`

**Interfaces:**
- Consumes: `kappa_table`, `sample_for_coding`.
- Produces: `summarize_validation(annotations: pd.DataFrame, codes: Sequence[str], threshold: float = 0.6) -> dict` — `{"codes": {code: {"kappa": float, "agreement": float, "precision": float, "recall": float, "n": int}}, "low": [code, ...]}`, где `precision` и `recall` считаются для словаря (`model_<code>`) против разметки первого кодировщика.

- [ ] **Step 1: Написать падающий тест**

```python
import pandas as pd

from src.rent.agreement import summarize_validation


def annotated():
    return pd.DataFrame(
        {
            "post_id": [1, 2, 3, 4],
            "coder": ["a", "a", "b", "b"],
            "pets": [1, 0, 1, 0],
            "model_pets": [1, 0, 1, 1],
        }
    )


def test_validation_reports_kappa_and_precision():
    report = summarize_validation(annotated(), ["pets"])
    assert report["codes"]["pets"]["kappa"] == 1.0
    assert report["codes"]["pets"]["precision"] == 0.667
    assert report["low"] == []


def test_disagreeing_coders_are_flagged_as_low():
    frame = annotated()
    frame.loc[2, "pets"] = 0
    report = summarize_validation(frame, ["pets"], threshold=0.9)
    assert "pets" in report["low"]
```

- [ ] **Step 2: Убедиться, что падает**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_agreement.py -v`
Expected: FAIL.

- [ ] **Step 3: Реализовать `summarize_validation` и скрипт**

Функция делит строки по `coder`, строит `kappa_table` для двух кодировщиков, по первому кодировщику считает `precision` (доля верных среди сработавших) и `recall` (доля найденных среди размеченных), собирает словарь и список кодов с каппой ниже порога. Скрипт читает `out/motives_coding_sample.csv`, печатает таблицу, пишет `out/motives_validation.json`.

- [ ] **Step 4: Прогнать и проверить**

Run: `.venv\Scripts\python.exe -m pytest tests/test_rent_agreement.py -v`
Expected: PASS.

Разметку выполняет автор: 200 объявлений, вслепую, дважды с интервалом. Пока файла нет, `motives_validation.json` не создаётся, и тетрадь печатает «проверка не проводилась».

- [ ] **Step 5: Коммит**

```bash
git add src/rent/agreement.py scripts/score_motives_validation.py tests/test_rent_agreement.py
git commit -m "feat(rent): score manual coding agreement for motive codes"
```
