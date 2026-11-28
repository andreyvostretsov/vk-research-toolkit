# Krasnoyarsk Rent Market Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Собрать объявления аренды Красноярска из VK за 2021–2026, разобрать их в таблицу и посчитать цены по месяцам, районам, комнатности и сезонам.

**Architecture:** Отдельная ветка `src/rent/` рядом с существующим дискурсивным конвейером. Сбор пишет компактный JSONL, `build` превращает посты в таблицу объявлений, `report` считает таблицы и графики. `project.yaml` и `ProjectProfile` не трогаем.

**Tech Stack:** Python 3.11, pandas, numpy, matplotlib, PyYAML, requests, pytest.

**Spec:** `docs/superpowers/specs/2026-11-28-krasnoyarsk-rent-market-design.md`

## Global Constraints

- Python 3.11.5, виртуальное окружение `.venv`; новых зависимостей не добавлять.
- Тесты не ходят в сеть; `pytest -q` зелёный; существующие 65 тестов не меняются.
- Пользовательские ошибки — по-русски; идентификаторы — по-английски.
- `src/pipeline.py`, `src/profiles.py`, `src/project.py` не меняются.
- Рыночная ветка не зависит от `project.yaml`; свой `rent.yaml`.
- Деньги в рублях, даты — в часовом поясе `Asia/Krasnoyarsk`.
- Основная выборка: квартиры, длительный срок, Красноярск, без дублей.

## Review Focus

- Объявление без цены или без периода: разбор не падает, строка не попадает в медианы, знаменатели в `quality.json` сходятся.
- Объявление с двумя ценами («45 000 в месяц, 3 000 в сутки»): месячная идёт в `price_rub`, суточная в `price_daily_rub`, в основную выборку не протекает дневная.
- Адрес в другом городе или «за городом»: `in_city=false`, в основную медиану не попадает.
- Сдвиг состава (рост доли студий): фиксированная корзина `rent_index.csv` не меняется от структуры предложения.
- Пустая или короткая страница `wall.get` посреди сбора: повторный запуск не создаёт дублей и не теряет уже собранное.

---

### Task 1: Конфигурация рыночной ветки

**Files:**
- Create: `src/rent/__init__.py`
- Create: `src/rent/config.py`
- Create: `tests/test_rent_config.py`
- Create: `tests/fixtures/rent/rent.yaml`
- Create: `tests/fixtures/rent/streets.csv` (заголовок `street,district`, одна строка)
- Create: `tests/fixtures/rent/microdistricts.csv` (заголовок `microdistrict,district`, одна строка)
- Create: `projects/krasnoyarsk_rent/rent.yaml`
- Create: `projects/krasnoyarsk_rent/data/rent/streets.csv` (заголовок `street,district`)
- Create: `projects/krasnoyarsk_rent/data/rent/microdistricts.csv` (заголовок `microdistrict,district`)

**Interfaces:**
- Produces: `ConfigError(ValueError)`, `Period(start: date, end: date)`, `RentConfig` с полями `name: str`, `timezone: str`, `period: Period`, `groups: tuple[str, ...]`, `optional_groups: tuple[str, ...]`, `raw_dir: Path`, `out_dir: Path`, `streets_csv: Path`, `microdistricts_csv: Path`, `monthly_price_min: int`, `monthly_price_max: int`, `area_min: float`, `area_max: float`, `min_ads_per_month: int`, `root: Path`; `load_rent_config(path: Path) -> RentConfig`.

- [ ] **Step 1: Написать падающий тест**

```python
# tests/test_rent_config.py
from datetime import date
import pytest
from src.rent.config import ConfigError, load_rent_config

FIXTURE = "tests/fixtures/rent/rent.yaml"

FIXTURE_TEXT = """name: rent_fixture
timezone: Asia/Krasnoyarsk
period: {start: 2021-11-01, end: 2026-10-31}
groups: [besposrednika_krsk, arendav24]
optional_groups: [arenda_in_krasnoyarsk]
paths: {raw: data/rent/raw, out: data/rent/out, streets: data/rent/streets.csv, microdistricts: data/rent/microdistricts.csv}
validation: {monthly_price_min: 3000, monthly_price_max: 500000, area_min: 8, area_max: 300, min_ads_per_month: 30}
"""

def test_loads_period_groups_and_resolves_paths():
    cfg = load_rent_config(FIXTURE)
    assert cfg.period.start == date(2021, 11, 1)
    assert cfg.period.end == date(2026, 10, 31)
    assert cfg.groups == ("besposrednika_krsk", "arendav24")
    assert cfg.optional_groups == ("arenda_in_krasnoyarsk",)
    assert cfg.raw_dir.name == "raw" and cfg.raw_dir.is_absolute()
    assert cfg.monthly_price_min == 3000

def test_rejects_unknown_timezone(tmp_path):
    bad = tmp_path / "rent.yaml"
    bad.write_text(FIXTURE_TEXT.replace("Asia/Krasnoyarsk", "Mars/Olympus"), encoding="utf-8")
    with pytest.raises(ConfigError, match="timezone"):
        load_rent_config(bad)

def test_rejects_empty_groups(tmp_path):
    bad = tmp_path / "rent.yaml"
    bad.write_text(FIXTURE_TEXT.replace("groups: [besposrednika_krsk, arendav24]", "groups: []"), encoding="utf-8")
    with pytest.raises(ConfigError, match="groups"):
        load_rent_config(bad)
```

Фикстура `tests/fixtures/rent/rent.yaml`:

```yaml
name: rent_fixture
timezone: Asia/Krasnoyarsk
period: {start: 2021-11-01, end: 2026-10-31}
groups: [besposrednika_krsk, arendav24]
optional_groups: [arenda_in_krasnoyarsk]
paths: {raw: data/rent/raw, out: data/rent/out, streets: data/rent/streets.csv, microdistricts: data/rent/microdistricts.csv}
validation: {monthly_price_min: 3000, monthly_price_max: 500000, area_min: 8, area_max: 300, min_ads_per_month: 30}
```

Там же создаются пустые CSV-справочники. `FIXTURE_TEXT` в тесте — тот же YAML строкой.

- [ ] **Step 2: Убедиться, что тест падает**

Run: `pytest tests/test_rent_config.py -v`
Expected: FAIL с `ModuleNotFoundError: No module named 'src.rent'`.

- [ ] **Step 3: Реализовать `src/rent/config.py`**

`load_rent_config` читает YAML, проверяет обязательные ключи, разрешает пути относительно каталога конфига. Порядок проверок: сначала `timezone`, `groups`, `period`, `validation`, потом существование файлов справочников. `timezone` проверяется через `zoneinfo.ZoneInfo`, `period.start <= period.end`, `groups` непустой, `monthly_price_min < monthly_price_max`, `area_min < area_max`. Все ошибки — `ConfigError` с русским текстом, содержащим имя поля (`timezone`, `groups`, `period`, `paths`, `validation`).

`projects/krasnoyarsk_rent/rent.yaml` — те же ключи с настоящими группами:

```yaml
name: krasnoyarsk_rent
timezone: Asia/Krasnoyarsk
period: {start: 2021-11-01, end: 2026-10-31}
groups: [besposrednika_krsk, arendav24, club80318218, kras_arenda, find.home.krasnoyarsk]
optional_groups: [arenda_in_krasnoyarsk]
paths: {raw: data/rent/raw, out: data/rent/out, streets: data/rent/streets.csv, microdistricts: data/rent/microdistricts.csv}
validation: {monthly_price_min: 3000, monthly_price_max: 500000, area_min: 8, area_max: 300, min_ads_per_month: 30}
```

Каталоги `data/rent/...` создаются при первом сборе.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_config.py -v`
Expected: 3 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent tests/test_rent_config.py tests/fixtures/rent projects/krasnoyarsk_rent
git commit -m "feat(rent): config loader for rent market branch"
```

---

### Task 2: Разбор объявления

**Files:**
- Create: `src/rent/extract.py`
- Create: `tests/test_rent_extract.py`

**Interfaces:**
- Produces: `ParsedAd` (frozen dataclass) с полями `price_rub: float | None`, `price_raw: str`, `price_kind: str` (`"monthly" | "daily" | "unknown"`), `price_inferred: bool`, `price_daily_rub: float | None`, `area_m2: float | None`, `rooms: int | None` (0 — студия, −1 — комната), `segment: str` (`"apartment" | "room" | "unknown"`), `is_daily: bool`, `utilities_included: bool`, `deposit: bool`, `owner_claim: bool`, `agent_claim: bool`, `is_commercial: bool`, `is_sale: bool`, `is_demand: bool`, `parse_confidence: str` (`"high" | "medium" | "low"`); `parse_ad(text: str, *, monthly_min: int = 3000, monthly_max: int = 500000, daily_max: int = 15000, area_min: float = 8.0, area_max: float = 300.0) -> ParsedAd`.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_extract.py
import pytest
from src.rent.extract import parse_ad

@pytest.mark.parametrize(
    "text, price, kind, inferred, area, rooms",
    [
        ("Сдам 1-к квартиру 38 м² за 30 000 руб. в месяц", 30000, "monthly", False, 38, 1),
        ("Студия 25 кв.м, 25 000 ₽", 25000, "monthly", True, 25, 0),
        ("Сдам 2-к 54 м², 45 000 в месяц, посуточно 3 000", 45000, "monthly", False, 54, 2),
        ("Сдам комнату 12 м², 11 500", 11500, "monthly", True, 12, -1),
        ("Аренда 30к, 1 комнатная, 40 кВ/м", 30000, "monthly", True, 40, 1),
        ("Трёшка 70 квадратов, цена 55 000", 55000, "monthly", True, 70, 3),
        ("Без цены, 2-к квартира 60 м²", None, "unknown", False, 60, 2),
    ],
)
def test_price_area_rooms(text, price, kind, inferred, area, rooms):
    ad = parse_ad(text)
    assert (ad.price_rub, ad.price_kind, ad.price_inferred, ad.area_m2, ad.rooms) == (
        price, kind, inferred, area, rooms
    )

def test_daily_only_goes_to_daily_field():
    ad = parse_ad("Посуточно 2 700 р./сут., студия 30 м²")
    assert ad.price_kind == "daily" and ad.is_daily is True
    assert ad.price_rub is None and ad.price_daily_rub == 2700

def test_two_prices_monthly_wins():
    ad = parse_ad("Сдам 2-к 54 м², 45 000 в месяц, посуточно 3 000")
    assert (ad.price_rub, ad.price_daily_rub, ad.price_kind) == (45000, 3000, "monthly")

def test_room_segment():
    assert parse_ad("Сдам комнату 12 м², 11 500").segment == "room"

def test_flags():
    text = "Собственник, не агентство. Сдам 1-к, всё включено, залог 5 000, 30 000 в месяц"
    ad = parse_ad(text)
    assert ad.owner_claim and not ad.agent_claim and ad.utilities_included and ad.deposit
    assert parse_ad("Агентство, комиссия 50%, 1-к 30 000").agent_claim
    assert parse_ad("Сдам офис 100 м², 60 000").is_commercial
    assert parse_ad("Продам 2-к 60 м², 6 500 000").is_sale
    assert parse_ad("Сниму 1-к до 30 000").is_demand

def test_confidence():
    assert parse_ad("Сдам 1-к 38 м², 30 000 в месяц").parse_confidence == "high"
    assert parse_ad("Сдам 1-к, 30 000 в месяц").parse_confidence == "medium"
    assert parse_ad("Сдам квартиру, звоните").parse_confidence == "low"
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_extract.py -v`
Expected: FAIL, модуль не найден.

- [ ] **Step 3: Реализовать `parse_ad`**

Порядок: нормализовать пробелы → найти все числа с разделителями и единицами (`₽`, `руб`, `р.`, `тыс`, `к`, `млн`) → отобрать кандидатов в цену по близости к маркерам «цена», «аренда», «за», «в месяц», «в сутки» → определить период по маркерам и диапазонам из спеки (`5 000–200 000` без маркера → monthly + `price_inferred=True`; до 5 000 → unknown; больше 200 000 → unknown) → метраж по `м²|м2|кв.м|кВ/м|квадрат` в диапазоне → комнатность по словарю (`студия`, `гостинка`, `комната`, `1-к`, `однушка`, `двушка`, `трёшка`, `N комнатная`) → флаги словарями → уверенность по наличию цены, метража и комнатности.

Если в тексте две цены с маркерами «месяц» и «сутки», месячная идёт в `price_rub`, суточная в `price_daily_rub`, `price_kind="monthly"`. Отрицания учитывать: «не агентство», «без комиссии», «без посредников» не выставляют `agent_claim`; «без коммуналки» не выставляет `utilities_included`.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_extract.py -v`
Expected: все passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/extract.py tests/test_rent_extract.py
git commit -m "feat(rent): parse price, area, rooms and flags from ad text"
```

---

### Task 3: Район, микрорайон и город

**Files:**
- Create: `src/rent/geo.py`
- Create: `tests/test_rent_geo.py`
- Create: `tests/fixtures/rent/streets.csv`, `tests/fixtures/rent/microdistricts.csv` (реальные строки для теста)

**Interfaces:**
- Produces: `Place(district: str | None, microdistrict: str | None, street: str | None, in_city: bool | None)`; `GeoResolver(streets: Mapping[str, str], microdistricts: Mapping[str, str], other_cities: Sequence[str] = ())`; метод `resolve(text: str) -> Place`; конструктор `GeoResolver.from_csv(streets_csv: Path, microdistricts_csv: Path) -> GeoResolver`; константа `DISTRICTS: tuple[str, ...]` из семи названий.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_geo.py
from src.rent.geo import DISTRICTS, GeoResolver, Place

RESOLVER = GeoResolver(
    streets={"ленина": "Центральный", "свободный": "Свердловский", "мира": "Центральный"},
    microdistricts={"солнечный": "Советский", "академгородок": "Октябрьский"},
    other_cities=("дивногорск", "сосновоборск", "емельяново"),
)

def test_explicit_district_wins():
    place = RESOLVER.resolve("Октябрьский р-н, мкр. Солнечный, ул. Ленина 12")
    assert place.district == "Октябрьский"
    assert place.microdistrict == "Солнечный"
    assert place.street == "Ленина"

def test_microdistrict_rolls_up():
    place = RESOLVER.resolve("Сдам студию, мкр. Солнечный")
    assert (place.district, place.microdistrict) == ("Советский", "Солнечный")

def test_street_dictionary():
    place = RESOLVER.resolve("1-к квартира, ул. Свободный 12")
    assert (place.district, place.street) == ("Свердловский", "Свободный")

def test_other_city():
    place = RESOLVER.resolve("Дивногорск, ул. Ленина 3")
    assert place.in_city is False and place.district == "пригород"

def test_no_address():
    place = RESOLVER.resolve("Сдам уютную квартиру, звоните")
    assert place == Place(district=None, microdistrict=None, street=None, in_city=None)

def test_all_seven_districts_present():
    assert len(DISTRICTS) == 7 and "Центральный" in DISTRICTS

def test_from_csv(tmp_path):
    (tmp_path / "streets.csv").write_text("street,district\nленина,Центральный\n", encoding="utf-8")
    (tmp_path / "microdistricts.csv").write_text("microdistrict,district\nсолнечный,Советский\n", encoding="utf-8")
    resolver = GeoResolver.from_csv(tmp_path / "streets.csv", tmp_path / "microdistricts.csv")
    assert resolver.resolve("ул. Ленина").district == "Центральный"
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_geo.py -v`
Expected: FAIL, модуль не найден.

- [ ] **Step 3: Реализовать `GeoResolver.resolve`**

Порядок: явный район по названию из `DISTRICTS` (учитывать «р-н», «район», падежи) → микрорайон по словарю → улица по словарю (совпадение начала улицы после «ул.», «пр.», «проспект» или как отдельного слова) → иначе пусто. Название улицы возвращается с заглавной первой буквы. Другой город из `other_cities` или фраза «за городом» даёт `in_city=False`, `district="пригород"`. Если явный район противоречит микрорайону, побеждает явный район, микрорайон сохраняется. `from_csv` читает два CSV с заголовками `street,district` и `microdistrict,district`, приводит ключи к нижнему регистру.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_geo.py -v`
Expected: 7 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/geo.py tests/test_rent_geo.py tests/fixtures/rent
git commit -m "feat(rent): resolve district, microdistrict and city from ad text"
```

---

### Task 4: Таблица объявлений и дедупликация

**Files:**
- Create: `src/rent/clean.py`
- Create: `tests/test_rent_clean.py`

**Interfaces:**
- Consumes: `parse_ad`, `GeoResolver`, `RentConfig`.
- Produces: `ADS_COLUMNS: tuple[str, ...]` ровно в таком порядке:

```python
ADS_COLUMNS = (
    "post_id", "group_id", "group_screen", "date", "month", "url", "text",
    "price_rub", "price_raw", "price_kind", "price_inferred", "price_daily_rub",
    "area_m2", "rooms", "segment", "district", "microdistrict", "in_city", "street",
    "is_daily", "utilities_included", "deposit", "owner_claim", "agent_claim",
    "is_commercial", "is_sale", "is_demand", "duplicate_of", "parse_confidence",
    "parse_version",
)
```

`normalize_text(text: str) -> str`; `mark_duplicates(df: pd.DataFrame, *, exact_days: int = 30, near_days: int = 14, jaccard: float = 0.85) -> pd.DataFrame`; `build_ads(posts: Iterable[dict], resolver: GeoResolver, config: RentConfig | None = None) -> pd.DataFrame`; `clean_ads(ads: pd.DataFrame) -> pd.DataFrame`.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_clean.py
import pandas as pd
from src.rent.clean import build_ads, clean_ads, mark_duplicates, normalize_text
from src.rent.geo import GeoResolver

def test_normalize_text_strips_noise():
    assert normalize_text("СДАМ 1-к!!! тел. +7 (923) 111-22-33 https://vk.com/x") == "сдам 1-к"

def _ad(post_id, date, text, price=30000, area=38.0, rooms=1):
    return {
        "post_id": post_id, "date": date, "text": text, "price_rub": price,
        "area_m2": area, "rooms": rooms, "duplicate_of": None,
        "price_kind": "monthly", "segment": "apartment", "in_city": True,
    }

def test_exact_duplicate_within_window():
    df = pd.DataFrame([
        _ad(1, "2024-01-01", "Сдам 1-к 38 м² 30 000"),
        _ad(2, "2024-01-05", "Сдам 1-к 38 м² 30 000"),
        _ad(3, "2024-03-20", "Сдам 1-к 38 м² 30 000"),
    ])
    result = mark_duplicates(df)
    assert result.loc[1, "duplicate_of"] == 1
    assert pd.isna(result.loc[2, "duplicate_of"])

def test_build_ads_parses_and_joins_geo():
    resolver = GeoResolver(streets={"ленина": "Центральный"}, microdistricts={})
    posts = [{
        "post_id": 10, "group_id": -1, "date": "2023-05-01T10:00:00+07:00",
        "text": "Сдам 1-к 38 м² на ул. Ленина, 30 000 в месяц", "url": "https://vk.com/wall-1_10",
    }]
    df = build_ads(posts, resolver, None)
    row = df.iloc[0]
    assert row["price_rub"] == 30000 and row["district"] == "Центральный"
    assert row["rooms"] == 1 and row["post_id"] == 10
    assert row["month"] == "2023-05"

def test_clean_ads_drops_duplicates_rooms_daily_and_outside():
    df = pd.DataFrame([
        _ad(1, "2024-01-01", "a"),
        _ad(2, "2024-01-02", "b"),
        _ad(3, "2024-01-03", "c"),
        _ad(4, "2024-01-04", "d"),
    ])
    df.loc[1, "duplicate_of"] = 1
    df.loc[2, "segment"] = "room"
    df.loc[3, "price_kind"] = "daily"
    cleaned = clean_ads(df)
    assert list(cleaned["post_id"]) == [1]
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_clean.py -v`
Expected: FAIL, модуль не найден.

- [ ] **Step 3: Реализовать**

`normalize_text`: нижний регистр, вырезать телефоны (`+7...`, `8-9...`), ссылки, эмодзи и пунктуацию, схлопнуть пробелы; дефис внутри слова (`1-к`) сохранять.

`mark_duplicates`: точный ключ — `нормализованный текст|цена|метраж`, окно 30 дней; первый по дате остаётся, остальные получают `duplicate_of`. Второй проход — шинглы по 4 слова, Жаккар ≥ 0,85, окно 14 дней, только для строк без `duplicate_of`; при разных ценах не помечать.

`build_ads`: строки JSONL (`post_id`, `group_id`, `group_screen`, `date`, `text`, `url`) → `parse_ad` + `resolver.resolve` → строки по `ADS_COLUMNS` → `DataFrame` с `date` как datetime, `month` как `YYYY-MM` и пустым `duplicate_of`; в конце вызывает `mark_duplicates`. `config` используется для диапазонов цены и метража.

`clean_ads`: `duplicate_of is null`, `price_kind == "monthly"`, `price_rub` не пусто, `segment == "apartment"`, `in_city is not False`.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_clean.py -v`
Expected: 4 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/clean.py tests/test_rent_clean.py
git commit -m "feat(rent): build ads table, deduplicate and filter main sample"
```

---

### Task 5: Сбор постов с докачкой

**Files:**
- Create: `src/rent/collect.py`
- Create: `tests/test_rent_collect.py`

**Interfaces:**
- Consumes: `RentConfig`, `VKClient` (`get_group(ref) -> GroupInfo`, `call(method, **params) -> dict`).
- Produces: `CollectResult(group: str, posts: int, oldest: date, newest: date)`; `collect_posts(config: RentConfig, client, *, refresh: bool = False, max_posts: int = 300000, page_size: int = 100, include_optional: bool = True) -> list[CollectResult]`; файл `raw/<screen>.jsonl` со строками `{"post_id", "group_id", "group_screen", "date", "text", "url", "comments_count", "is_pinned", "marked_as_ads"}` и `raw/<screen>.meta.json` с `{"screen", "group_id", "count", "oldest_date", "newest_date", "optional"}`. `include_optional=True` добавляет к `groups` ещё и `optional_groups`.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_collect.py
import json
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from src.rent.collect import collect_posts
from src.rent.config import load_rent_config

FIXTURE = "tests/fixtures/rent/rent.yaml"

class FakeClient:
    def __init__(self, pages, group_id=-10):
        self.pages = pages
        self.group_id = group_id
        self.calls = []

    def get_group(self, ref):
        return SimpleNamespace(group_id=self.group_id, screen_name=ref, name="Test")

    def call(self, method, **params):
        self.calls.append(dict(params))
        return {"count": 999, "items": self.pages.get(params["offset"], [])}

def _post(i, when):
    return {"id": i, "date": int(when.timestamp()), "text": f"Сдам 1-к {i}",
            "comments": {"count": 0}, "is_pinned": 0, "marked_as_ads": 0}

def _cfg(tmp_path):
    return replace(load_rent_config(FIXTURE), raw_dir=tmp_path)

def test_writes_jsonl_and_meta_and_stops_at_cutoff(tmp_path):
    cfg = _cfg(tmp_path)
    client = FakeClient({
        0: [_post(3, datetime(2026, 10, 1, tzinfo=timezone.utc))],
        100: [_post(2, datetime(2021, 9, 1, tzinfo=timezone.utc))],
    })
    results = collect_posts(cfg, client)
    assert results[0].posts == 1
    lines = (tmp_path / "besposrednika_krsk.jsonl").read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[0])
    assert row["post_id"] == 3 and row["group_screen"] == "besposrednika_krsk"
    meta = json.loads((tmp_path / "besposrednika_krsk.meta.json").read_text(encoding="utf-8"))
    assert meta["count"] == 1 and meta["oldest_date"].startswith("2026-10-01")

def test_resume_starts_after_collected_rows(tmp_path):
    cfg = _cfg(tmp_path)
    first = FakeClient({0: [_post(5, datetime(2026, 10, 1, tzinfo=timezone.utc)),
                            _post(4, datetime(2026, 9, 1, tzinfo=timezone.utc))]})
    collect_posts(cfg, first)
    second = FakeClient({2: [_post(6, datetime(2026, 10, 2, tzinfo=timezone.utc))]})
    collect_posts(cfg, second)
    offsets = [call["offset"] for call in second.calls if call.get("owner_id") == -10]
    assert offsets[0] == 2
    ids = sorted(json.loads(line)["post_id"]
                 for line in (tmp_path / "besposrednika_krsk.jsonl").read_text(encoding="utf-8").splitlines())
    assert ids == [4, 5, 6]

def test_empty_page_does_not_raise(tmp_path):
    cfg = _cfg(tmp_path)
    client = FakeClient({0: [_post(3, datetime(2026, 10, 1, tzinfo=timezone.utc))], 100: []})
    results = collect_posts(cfg, client)
    assert results[0].posts == 1

def test_client_error_mentions_group(tmp_path):
    class Broken(FakeClient):
        def call(self, method, **params):
            raise RuntimeError("VK error 6: too many requests")
    cfg = _cfg(tmp_path)
    with pytest.raises(RuntimeError, match="besposrednika_krsk"):
        collect_posts(cfg, Broken({}))
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_collect.py -v`
Expected: FAIL, модуль не найден.

- [ ] **Step 3: Реализовать**

`collect_posts`: для каждой группы из `groups` (и `optional_groups`, если `include_optional`) `get_group`, затем страницы по 100 через `client.call("wall.get", owner_id=-group.group_id, count=100, offset=offset, filter="all")`. Остановка: пустая страница, `offset >= count`, или все даты постов старше `period.start` локального времени; пост старше границы не добавляется. `refresh=True` удаляет существующие файлы группы. Иначе `offset` начинается с числа уже собранных строк, новые строки дописываются в конец. `RuntimeError` от клиента оборачивать с именем группы и пробрасывать. После группы писать `meta.json` с датами в ISO и флагом `optional`.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_collect.py -v`
Expected: 4 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/collect.py tests/test_rent_collect.py
git commit -m "feat(rent): collect wall posts with offset resume"
```

---

### Task 6: Таблицы цен

**Files:**
- Create: `src/rent/aggregate.py`
- Create: `tests/test_rent_aggregate.py`

**Interfaces:**
- Consumes: `ADS_COLUMNS` из `src/rent/clean.py`.
- Produces: `MIN_ADS_PER_MONTH = 30`, `MIN_DISTRICT_ADS = 20`; `monthly_table(ads, *, min_n: int = MIN_ADS_PER_MONTH) -> pd.DataFrame` (`month, n, median, mean, p25, p75, median_per_m2, below_threshold`); `district_table(ads, *, period: str = "month", min_n: int = MIN_DISTRICT_ADS) -> pd.DataFrame` (`district, period, n, median, median_per_m2`); `rooms_table(ads) -> pd.DataFrame` (`rooms, month, n, median`); `seasonality_table(ads) -> pd.DataFrame` (`month_of_year, median_deviation, n_years`); `composition_table(ads) -> pd.DataFrame` (`month, n, share_studio, share_room, share_daily, share_utilities, share_owner, share_agent`); `index_table(ads) -> pd.DataFrame` (`month, n, median`); `quality_report(ads, posts_total: int, unknown_streets: Sequence[str] = ()) -> dict`.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_aggregate.py
import pandas as pd
from src.rent.aggregate import (
    composition_table, district_table, index_table, monthly_table,
    quality_report, rooms_table, seasonality_table,
)

def frame():
    rows = []
    for month, prices, district in [
        ("2024-01", [30000, 32000, 34000], "Центральный"),
        ("2024-01", [20000, 21000], "Советский"),
        ("2024-07", [40000, 42000, 44000], "Центральный"),
    ]:
        for i, price in enumerate(prices):
            rows.append({
                "post_id": f"{month}-{district}-{i}", "date": f"{month}-01",
                "month": month, "district": district, "rooms": 1,
                "area_m2": 40.0, "price_rub": price, "price_kind": "monthly",
                "price_inferred": False,
                "segment": "apartment", "in_city": True, "duplicate_of": None,
                "is_daily": False, "utilities_included": i == 0,
                "owner_claim": i == 1, "agent_claim": i == 2,
            })
    return pd.DataFrame(rows)

def test_monthly_medians():
    table = monthly_table(frame())
    assert table.loc[0, "n"] == 5
    assert table.loc[0, "median"] == 30000
    assert table.loc[0, "median_per_m2"] == 750
    assert not table.loc[0, "below_threshold"]

def test_district_threshold():
    table = district_table(frame(), min_n=3)
    assert set(table["district"]) == {"Центральный"}

def test_seasonality_deviation():
    table = seasonality_table(frame())
    july = table.set_index("month_of_year").loc[7]
    assert july["median_deviation"] > 0

def test_composition_shares():
    table = composition_table(frame())
    assert table.loc[0, "n"] == 5
    assert abs(table.loc[0, "share_owner"] - 0.4) < 1e-9

def test_index_basket():
    table = index_table(frame())
    assert table.loc[0, "n"] == 5

def test_quality_keys():
    report = quality_report(frame(), posts_total=100)
    for key in ("posts_total", "ads_total", "ads_clean", "duplicate_share",
                "price_inferred_share", "district_coverage", "in_city_null_share"):
        assert key in report
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_aggregate.py -v`
Expected: FAIL, модуль не найден.

- [ ] **Step 3: Реализовать**

`monthly_table`: `month` вычисляется из `date` как `YYYY-MM`; группировка по месяцу, `n`, median, mean, p25, p75, `median_per_m2` — медиана `price_rub / area_m2` только для строк с метражом; `below_threshold = n < min_n`. `district_table`: группировка по `district` и месяцу или году (`period`), строки с `n < min_n` отбрасываются. `rooms_table`: только `segment == "apartment"`, группировка по `rooms` и месяцу. `seasonality_table`: для каждого года — медиана года; для каждого календарного месяца — медиана отклонений `median_month / median_year - 1` по годам с непустыми месяцами. `composition_table`: знаменатель — строки без `duplicate_of`; доли студий (`rooms == 0`), комнат (`segment == "room"`), посуточных (`is_daily`), коммуналки, собственника, агентства; `n` — знаменатель. `index_table`: `rooms == 1`, `35 <= area_m2 <= 45`, месячная, дедуплицированная. `quality_report`: перечисленные ключи; отсутствующие колонки считать пустыми; `audit_errors: {}` по умолчанию, `parse_coverage_by_group` (доля строк с ценой и метражом по группам), `ads_per_month`, `unknown_streets` и `months_below_threshold`.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_aggregate.py -v`
Expected: 6 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/aggregate.py tests/test_rent_aggregate.py
git commit -m "feat(rent): monthly, district, seasonal and composition tables"
```

---

### Task 7: Отчёт, графики и выгрузка

**Files:**
- Create: `src/rent/report.py`
- Create: `tests/test_rent_report.py`

**Interfaces:**
- Consumes: таблицы из Task 6, `ADS_COLUMNS`.
- Produces: `write_tables(ads: pd.DataFrame, out_dir: Path, quality: dict, *, optional_groups: Sequence[str] = (), min_ads_per_month: int = 30) -> dict[str, Path]` (пишет `ads.csv`, `ads_clean.csv`, `rent_monthly.csv`, `rent_by_district.csv`, `rent_by_rooms.csv`, `rent_rooms_segment.csv`, `rent_daily.csv`, `rent_seasonality.csv`, `rent_composition.csv`, `rent_index.csv`, `rent_validation.csv`, `quality.json`); `write_plots(ads: pd.DataFrame, out_dir: Path) -> list[Path]` (4 PNG: `rent_monthly.png`, `rent_districts.png`, `rent_seasonality.png`, `rent_composition.png`); `write_readme(out_dir: Path, quality: dict, config) -> Path`.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_report.py
import json
import pandas as pd
from src.rent.report import write_plots, write_readme, write_tables

def sample():
    return pd.DataFrame([{
        "post_id": 1, "date": "2024-01-01", "month": "2024-01",
        "group_id": -1, "group_screen": "besposrednika_krsk", "text": "Сдам",
        "price_rub": 30000.0, "price_kind": "monthly",
        "area_m2": 40.0, "rooms": 1, "segment": "apartment", "district": "Центральный",
        "in_city": True, "duplicate_of": None, "is_daily": False,
        "utilities_included": False, "owner_claim": True, "agent_claim": False,
    }])

def test_writes_tables_and_quality(tmp_path):
    paths = write_tables(sample(), tmp_path, {"posts_total": 1})
    assert (tmp_path / "rent_monthly.csv").exists()
    assert (tmp_path / "ads.csv").exists()
    assert json.loads((tmp_path / "quality.json").read_text(encoding="utf-8"))["posts_total"] == 1

def test_writes_validation_for_optional_group(tmp_path):
    df = sample()
    df["group_screen"] = "arenda_in_krasnoyarsk"
    write_tables(df, tmp_path, {"posts_total": 1}, optional_groups=("arenda_in_krasnoyarsk",))
    assert (tmp_path / "rent_validation.csv").exists()

def test_writes_four_png(tmp_path):
    files = write_plots(sample(), tmp_path)
    assert len(files) == 4
    assert all(path.stat().st_size > 1000 for path in files)

def test_readme_mentions_asking_prices(tmp_path):
    path = write_readme(tmp_path, {"posts_total": 1}, None)
    text = path.read_text(encoding="utf-8")
    assert "запрашиваем" in text.lower()
```

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_report.py -v`
Expected: FAIL, модуль не найден.

- [ ] **Step 3: Реализовать**

`write_tables` прогоняет `clean_ads` для `ads_clean.csv`, вызывает функции Task 6 (порог месяца — `min_ads_per_month`), пишет CSV в UTF-8 с `index=False`; `rent_rooms_segment.csv` и `rent_daily.csv` — `monthly_table` по подвыборкам комнат и посуточных; `rent_validation.csv` — всегда, даже пустой: месячные медианы 2025-01…2026-10 отдельно по каждой группе из `optional_groups` и по остальным; `quality.json` — `ensure_ascii=False, indent=2`. `write_plots` использует `matplotlib.use("Agg")` до импорта `pyplot`, рисует 4 графика, подписи по-русски. `write_readme` — короткий текст с числом объявлений, периодом, оговоркой «запрашиваемые ставки, не сделочные» и списком файлов.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_report.py -v`
Expected: 4 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/report.py tests/test_rent_report.py
git commit -m "feat(rent): tables, plots and quality report"
```

---

### Task 8: CLI и сквозной офлайн-прогон

**Files:**
- Create: `src/rent/cli.py`
- Modify: `src/cli.py:143-157` (ветка `rent` до загрузки профиля)
- Modify: `src/cli.py:22-51` (регистрация подкоманд)
- Create: `tests/test_rent_cli.py`
- Create: `tests/fixtures/rent/posts.jsonl`

**Interfaces:**
- Consumes: `load_rent_config`, `collect_posts`, `build_ads`, `clean_ads`, `write_tables`, `write_plots`, `write_readme`.
- Produces: `add_rent_parser(subparsers) -> None`; `rent_main(args: argparse.Namespace) -> int`; коды: 0 — успех, 2 — ошибка конфига или отсутствующий вход, 1 — нет данных.

- [ ] **Step 1: Написать падающие тесты**

```python
# tests/test_rent_cli.py
import shutil
from src.cli import build_parser, main

CONFIG_TEXT = """name: rent_fixture
timezone: Asia/Krasnoyarsk
period: {start: 2021-11-01, end: 2026-10-31}
groups: [besposrednika_krsk]
optional_groups: []
paths: {raw: data/rent/raw, out: data/rent/out, streets: data/rent/streets.csv, microdistricts: data/rent/microdistricts.csv}
validation: {monthly_price_min: 3000, monthly_price_max: 500000, area_min: 8, area_max: 300, min_ads_per_month: 30}
"""

def test_parser_recognizes_rent_subcommands():
    args = build_parser().parse_args(["rent", "report", "--config", "x/rent.yaml"])
    assert args.command == "rent" and args.rent_command == "report"

def test_missing_config_exit_2(capsys):
    code = main(["rent", "build", "--config", "nope/rent.yaml"])
    assert code == 2
    assert "rent.yaml" in capsys.readouterr().err

def test_build_and_report_offline(tmp_path):
    project = tmp_path / "proj"
    (project / "data/rent/raw").mkdir(parents=True)
    shutil.copy("tests/fixtures/rent/posts.jsonl", project / "data/rent/raw/besposrednika_krsk.jsonl")
    (project / "data/rent/streets.csv").write_text("street,district\nленина,Центральный\n", encoding="utf-8")
    (project / "data/rent/microdistricts.csv").write_text("microdistrict,district\n", encoding="utf-8")
    config = project / "rent.yaml"
    config.write_text(CONFIG_TEXT, encoding="utf-8")

    assert main(["rent", "build", "--config", str(config)]) == 0
    assert (project / "data/rent/out/ads.csv").exists()
    assert main(["rent", "report", "--config", str(config)]) == 0
    assert (project / "data/rent/out/rent_monthly.csv").exists()
```

`tests/fixtures/rent/posts.jsonl` — три строки:

```json
{"post_id": 1, "group_id": -1, "group_screen": "besposrednika_krsk", "date": "2024-01-10T10:00:00+07:00", "text": "Сдам 1-к 38 м², ул. Ленина, 30 000 в месяц", "url": ""}
{"post_id": 2, "group_id": -1, "group_screen": "besposrednika_krsk", "date": "2024-02-10T10:00:00+07:00", "text": "Сдам комнату 12 м², 11 500", "url": ""}
{"post_id": 3, "group_id": -1, "group_screen": "besposrednika_krsk", "date": "2024-02-11T10:00:00+07:00", "text": "Дивногорск, 1-к 40 м², 25 000", "url": ""}
```

Третий тест собирает временный `rent.yaml` с путями внутри `tmp_path` и вызывает `main(["rent", "build", "--config", ...])`, затем `main(["rent", "report", "--config", ...])`; ожидает код 0 и наличие `rent_monthly.csv`.

- [ ] **Step 2: Убедиться, что тесты падают**

Run: `pytest tests/test_rent_cli.py -v`
Expected: FAIL на `rent_command`.

- [ ] **Step 3: Реализовать**

`add_rent_parser`: подпарсер `rent` с вложенными `collect` (`--config`, `--refresh`, `--token`, `--delay`), `build`, `report`. `rent_main` загружает конфиг, выполняет команду, ловит `ConfigError`/`FileNotFoundError` → stderr + 2. В `src/cli.py` в `main` после парсинга: `if args.command == "rent": return rent_main(args)` до `_load_profile`. Ветка `collect` создаёт `VKClient` с токеном из `--token` или `VK_TOKEN`, вызывает `collect_posts`; `build` собирает `GeoResolver.from_csv(config.streets_csv, config.microdistricts_csv)`, читает все `*.jsonl` из `raw_dir`, строит и пишет `ads.csv`; `report` читает `ads.csv`, передаёт `optional_groups` и `min_ads_per_month` из конфига, пишет таблицы, графики, readme.

- [ ] **Step 4: Прогнать тесты**

Run: `pytest tests/test_rent_cli.py -v`
Expected: 3 passed.

- [ ] **Step 5: Коммит**

```bash
git add src/rent/cli.py src/cli.py tests/test_rent_cli.py tests/fixtures/rent/posts.jsonl
git commit -m "feat(rent): CLI subcommands and offline end-to-end build"
```

---

### Task 9: Запуск исследования и калибровка справочников

**Files:**
- Modify: `projects/krasnoyarsk_rent/rent.yaml` (если нужно)
- Modify: `projects/krasnoyarsk_rent/data/rent/streets.csv`
- Modify: `projects/krasnoyarsk_rent/data/rent/microdistricts.csv`
- Modify: `docs/superpowers/specs/2026-11-28-krasnoyarsk-rent-market-design.md` (только если калибровка изменила правила)

**Interfaces:**
- Consumes: всё предыдущее.
- Produces: собранные `data/rent/raw/*.jsonl`, таблицы в `data/rent/out/`, заполненные справочники.

- [ ] **Step 1: Собрать данные**

Run: `python vk_research.py rent collect --config projects/krasnoyarsk_rent/rent.yaml`
Expected: по каждой группе печатается число постов и самая старая дата; файлы `*.jsonl` появляются; ошибка `VK_TOKEN` → код 2.

- [ ] **Step 2: Собрать таблицу и посмотреть покрытие**

Run: `python vk_research.py rent build --config ...` затем `python vk_research.py rent report --config ...`
Expected: `quality.json` с `district_coverage`; `ads.csv` с числом строк; `rent_validation.csv` с медианами по `arenda_in_krasnoyarsk`.

- [ ] **Step 3: Аудит 200 объявлений**

Случайные 200 строк `ads.csv` выгрузить в `audit.csv`; вручную проверить цену, метраж, комнатность, район; посчитать долю ошибок по каждому полю и записать в `quality.json` ключ `audit_errors`. Если ошибка цены выше 5%, поправить правила `extract.py` и повторить сборку.

- [ ] **Step 4: Дополнить словарь улиц**

Взять `unknown_streets.csv` (топ по частоте), добавить улицы в `streets.csv` через карту Красноярска, пересобрать. Повторять, пока `district_coverage` не достигнет 0.8 среди объявлений с адресом или пока новые улицы не перестанут добавлять покрытие.

- [ ] **Step 5: Финальная проверка и коммит**

Run: `pytest -q`
Expected: все тесты зелёные, включая 65 существующих.

```bash
git add projects/krasnoyarsk_rent/data/rent/streets.csv projects/krasnoyarsk_rent/data/rent/microdistricts.csv projects/krasnoyarsk_rent/rent.yaml
git commit -m "data(rent): calibrated street and microdistrict dictionaries"
```
