from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd


GEORGIA_TOPONYMS: dict[str, tuple[str, ...]] = {
    "Georgia": ("georgia", "грузия", "сакартвело", "картвело"),
    # Cities and towns.
    "Tbilisi": ("tbilisi", "тифлис", "тбилиси"),
    "Batumi": ("batumi", "батуми"),
    "Kutaisi": ("kutaisi", "кутаиси"),
    "Rustavi": ("rustavi", "рустави"),
    "Gori": ("gori", "гори"),
    "Zugdidi": ("zugdidi", "зугдиди"),
    "Poti": ("poti", "поти"),
    "Telavi": ("telavi", "телави"),
    "Mtskheta": ("mtskheta", "мцхета"),
    "Gudauri": ("gudauri", "гудаури"),
    "Kazbegi": ("kazbegi", "stepantsminda", "казбеги", "степанцминда"),
    "Sighnaghi": ("sighnaghi", "сигнахи"),
    "Borjomi": ("borjomi", "боржоми"),
    "Bakuriani": ("bakuriani", "бакуриани"),
    "Kobuleti": ("kobuleti", "кобулети"),
    "Ureki": ("ureki", "уреки"),
    "Mestia": ("mestia", "местиа"),
    "Anaklia": ("anaklia", "анаклия"),
    # Regions.
    "Kakheti": ("kakheti", "кахетия"),
    "Adjara": ("adjara", "аджария"),
    "Svaneti": ("svaneti", "сванетия"),
    # Tbilisi districts and neighborhoods.
    "Vake": ("vake", "ваке", "ваки"),
    "Saburtalo": ("saburtalo", "сабуртало"),
    "Mtatsminda": ("mtatsminda", "мтацминда"),
    "Old Tbilisi": ("old tbilisi", "dzveli tbilisi", "старый тбилиси", "дзвели тбилиси"),
    "Chugureti": ("chugureti", "чугурети"),
    "Vera": ("vera", "вере"),
    "Avlabari": ("avlabari", "авлабари"),
    "Sololaki": ("sololaki", "сололаки"),
    "Marjanishvili": ("marjanishvili", "марджанишвили"),
    "Isani": ("isani", "исани"),
    "Samgori": ("samgori", "самгори"),
    "Gldani": ("gldani", "глдани"),
    "Didube": ("didube", "дидубе"),
    "Nadzaladevi": ("nadzaladevi", "надзаладеви"),
    "Varketili": ("varketili", "варкетили"),
    "Dighomi": ("dighomi", "дигоми", "диди дигоми", "большой дигоми"),
    "Nutsubidze": ("nutsubidze", "нуцубидзе"),
    "Delisi": ("delisi", "делиси"),
    "Vedzisi": ("vedzisi", "ведзиси"),
    "Bagebi": ("bagebi", "багеби"),
    "Ortachala": ("ortachala", "ортачала", "орточала"),
    "Abanotubani": ("abanotubani", "абанотубани"),
    "Narikala": ("narikala", "нарикала"),
    "Kukia": ("kukia", "кукия"),
    "Ponichala": ("ponichala", "поничала"),
    "Lilo": ("lilo", "лило"),
    "Tbilisi Sea": ("tbilisi sea", "тбилисское море"),
    "Rustaveli": ("rustaveli", "руставели"),
    "Freedom Square": ("freedom square", "площадь свободы"),
    # Batumi areas.
    "Old Batumi": ("old batumi", "старый батуми"),
    "New Boulevard": ("new boulevard", "новый бульвар"),
    "Gonio": ("gonio", "гонио"),
    "Kvariati": ("kvariati", "квариати"),
    "Chakvi": ("chakvi", "чакви"),
    "Makhinjauri": ("makhinjauri", "махинджаури"),
}

TOPONYM_META: dict[str, dict[str, str | None]] = {
    "Georgia": {"type": "country", "parent_city": None},
    "Tbilisi": {"type": "city", "parent_city": "Tbilisi"},
    "Batumi": {"type": "city", "parent_city": "Batumi"},
    "Kutaisi": {"type": "city", "parent_city": "Kutaisi"},
    "Rustavi": {"type": "city", "parent_city": "Rustavi"},
    "Gori": {"type": "city", "parent_city": "Gori"},
    "Zugdidi": {"type": "city", "parent_city": "Zugdidi"},
    "Poti": {"type": "city", "parent_city": "Poti"},
    "Telavi": {"type": "city", "parent_city": "Telavi"},
    "Mtskheta": {"type": "city", "parent_city": "Mtskheta"},
    "Gudauri": {"type": "city", "parent_city": "Gudauri"},
    "Kazbegi": {"type": "city", "parent_city": "Kazbegi"},
    "Sighnaghi": {"type": "city", "parent_city": "Sighnaghi"},
    "Borjomi": {"type": "city", "parent_city": "Borjomi"},
    "Bakuriani": {"type": "city", "parent_city": "Bakuriani"},
    "Kobuleti": {"type": "city", "parent_city": "Kobuleti"},
    "Ureki": {"type": "city", "parent_city": "Ureki"},
    "Mestia": {"type": "city", "parent_city": "Mestia"},
    "Anaklia": {"type": "city", "parent_city": "Anaklia"},
    "Kakheti": {"type": "region", "parent_city": None},
    "Adjara": {"type": "region", "parent_city": None},
    "Svaneti": {"type": "region", "parent_city": None},
}

for _district in (
    "Vake",
    "Saburtalo",
    "Mtatsminda",
    "Old Tbilisi",
    "Chugureti",
    "Vera",
    "Avlabari",
    "Sololaki",
    "Marjanishvili",
    "Isani",
    "Samgori",
    "Gldani",
    "Didube",
    "Nadzaladevi",
    "Varketili",
    "Dighomi",
    "Nutsubidze",
    "Delisi",
    "Vedzisi",
    "Bagebi",
    "Ortachala",
    "Abanotubani",
    "Narikala",
    "Kukia",
    "Ponichala",
    "Lilo",
    "Tbilisi Sea",
    "Rustaveli",
    "Freedom Square",
):
    TOPONYM_META[_district] = {"type": "district", "parent_city": "Tbilisi"}

for _area in (
    "Old Batumi",
    "New Boulevard",
    "Gonio",
    "Kvariati",
    "Chakvi",
    "Makhinjauri",
):
    TOPONYM_META[_area] = {"type": "district", "parent_city": "Batumi"}


def _normalize_text(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


_CYRILLIC_VOWELS = "аеёиоуыэюя"


def _alias_pattern(alias: str) -> re.Pattern[str]:
    """Compile an alias, allowing common Russian case endings.

    Russian place names in the corpus are inflected ("в Тбилиси", "в Батуми",
    "из Рустави"), so exact aliases miss most mentions. For longer Cyrillic
    aliases we match a stem plus up to three letters; short aliases stay
    exact to avoid false positives.
    """
    normalized = _normalize_text(alias)
    if re.search(r"[а-яё]", normalized) and len(normalized) >= 5:
        stem = normalized[:-1] if normalized[-1] in _CYRILLIC_VOWELS else normalized
        return re.compile(rf"(?<!\w){re.escape(stem)}[а-яё]{{0,3}}(?!\w)")
    return re.compile(rf"(?<!\w){re.escape(normalized)}(?!\w)")


_PATTERNS = {
    name: tuple(_alias_pattern(alias) for alias in aliases)
    for name, aliases in GEORGIA_TOPONYMS.items()
}


def extract_toponyms(text: str) -> list[str]:
    value = _normalize_text(text)
    return [name for name, patterns in _PATTERNS.items() if any(pattern.search(value) for pattern in patterns)]


def add_toponyms_column(df: pd.DataFrame, text_column: str = "text") -> pd.DataFrame:
    result = df.copy()
    if text_column not in result:
        result["toponyms"] = [[] for _ in range(len(result))]
        return result
    result["toponyms"] = result[text_column].map(extract_toponyms)
    return result


def toponym_frequency(df: pd.DataFrame) -> pd.DataFrame:
    exploded = _explode_toponyms(df)
    if exploded.empty:
        return pd.DataFrame(columns=["toponym", "type", "parent_city", "count", "share"])
    counts = exploded["toponym"].value_counts().rename_axis("toponym").reset_index(name="count")
    counts["share"] = counts["count"] / counts["count"].sum()
    return _with_meta(counts).sort_values(["count", "toponym"], ascending=[False, True]).reset_index(drop=True)


def top_toponyms(df: pd.DataFrame, limit: int = 10) -> list[str]:
    return toponym_frequency(df).head(limit)["toponym"].tolist()


def top_10_toponyms(df: pd.DataFrame) -> pd.DataFrame:
    return toponym_frequency(df).head(10)


def city_level_stats(df: pd.DataFrame) -> pd.DataFrame:
    exploded = _explode_toponyms(df)
    if exploded.empty:
        return pd.DataFrame(columns=["parent_city", "count", "share"])
    city_rows = exploded.dropna(subset=["parent_city"])
    if city_rows.empty:
        return pd.DataFrame(columns=["parent_city", "count", "share"])
    counts = city_rows["parent_city"].value_counts().rename_axis("parent_city").reset_index(name="count")
    counts["share"] = counts["count"] / counts["count"].sum()
    return counts.sort_values(["count", "parent_city"], ascending=[False, True]).reset_index(drop=True)


def district_level_stats(df: pd.DataFrame) -> pd.DataFrame:
    exploded = _explode_toponyms(df)
    if exploded.empty:
        return pd.DataFrame(columns=["toponym", "parent_city", "count", "share"])
    districts = exploded[exploded["type"] == "district"]
    if districts.empty:
        return pd.DataFrame(columns=["toponym", "parent_city", "count", "share"])
    counts = districts.groupby(["toponym", "parent_city"]).size().reset_index(name="count")
    totals = counts.groupby("parent_city")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return counts.sort_values(["parent_city", "count"], ascending=[True, False]).reset_index(drop=True)


def topics_per_toponym(df: pd.DataFrame) -> pd.DataFrame:
    exploded = _explode_toponyms(df)
    if exploded.empty or "topic_id" not in exploded:
        return pd.DataFrame(columns=["toponym", "type", "parent_city", "topic_id", "count", "share"])
    counts = exploded.groupby(["toponym", "topic_id"]).size().reset_index(name="count")
    totals = counts.groupby("toponym")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return _with_meta(counts).sort_values(["toponym", "count"], ascending=[True, False]).reset_index(drop=True)


def sentiment_per_toponym(df: pd.DataFrame) -> pd.DataFrame:
    exploded = _explode_toponyms(df)
    if exploded.empty or "sentiment" not in exploded:
        return pd.DataFrame(columns=["toponym", "type", "parent_city", "sentiment", "count", "share"])
    counts = exploded.groupby(["toponym", "sentiment"]).size().reset_index(name="count")
    totals = counts.groupby("toponym")["count"].transform("sum")
    counts["share"] = counts["count"] / totals
    return _with_meta(counts).sort_values(["toponym", "sentiment"]).reset_index(drop=True)


def random_samples_per_toponym(
    df: pd.DataFrame,
    top_n: int = 10,
    samples_per_toponym: int = 10,
    random_state: int = 42,
) -> pd.DataFrame:
    exploded = _explode_toponyms(df)
    if exploded.empty:
        return pd.DataFrame(columns=["toponym", "type", "parent_city", "doc_id", "topic_id", "sentiment", "text"])

    frames: list[pd.DataFrame] = []
    for toponym in top_toponyms(df, top_n):
        frame = exploded[exploded["toponym"] == toponym]
        sample_size = min(samples_per_toponym, len(frame))
        sampled = frame.sample(n=sample_size, random_state=random_state) if sample_size else frame
        columns = [
            column
            for column in ["toponym", "type", "parent_city", "doc_id", "topic_id", "sentiment", "text"]
            if column in sampled
        ]
        frames.append(sampled[columns])
    if not frames:
        return pd.DataFrame(columns=["toponym", "type", "parent_city", "doc_id", "topic_id", "sentiment", "text"])
    return pd.concat(frames, ignore_index=True)


def export_texts_by_toponym(
    df: pd.DataFrame,
    output_dir: Path,
    top_n: int = 10,
    samples_per_toponym: int = 50,
    random_state: int = 42,
) -> None:
    target = output_dir / "texts_by_toponym"
    target.mkdir(parents=True, exist_ok=True)
    samples = random_samples_per_toponym(df, top_n, samples_per_toponym, random_state)
    for toponym, frame in samples.groupby("toponym"):
        safe_name = _safe_filename(str(toponym))
        frame.to_csv(target / f"{safe_name}.csv", index=False, encoding="utf-8")


def _explode_toponyms(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "toponyms" not in df:
        return pd.DataFrame()
    result = df.copy()
    parsed = [_parse_toponyms(value) for value in result["toponyms"].tolist()]
    result["toponym"] = pd.Series(parsed, index=result.index, dtype="object")
    result = result.explode("toponym")
    result = result.dropna(subset=["toponym"])
    result = result[result["toponym"].astype(str).str.len() > 0]
    return _with_meta(result)


def _parse_toponyms(value: object) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if str(item)]
    if hasattr(value, "tolist") and not isinstance(value, str):
        items = value.tolist()
        if isinstance(items, list):
            return [str(item) for item in items if str(item)]
    if pd.isna(value):
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(";") if part.strip()]
    return []


def _with_meta(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    result["type"] = result["toponym"].map(lambda value: _meta_value(value, "type"))
    result["parent_city"] = result["toponym"].map(lambda value: _meta_value(value, "parent_city"))
    return result


def _meta_value(toponym: Any, key: str) -> str | None:
    return TOPONYM_META.get(str(toponym), {}).get(key)


def _safe_filename(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip().lower())
    return normalized.strip("_") or "toponym"
