"""Район, микрорайон, улица и город из текста объявления.

Порядок определения: явный район → микрорайон с известным родителем → словарь
улиц → пусто. Если назван другой населённый пункт или «за городом», объявление
помечается пригородным и в основную выборку не попадает.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

DISTRICTS: tuple[str, ...] = (
    "Центральный",
    "Железнодорожный",
    "Октябрьский",
    "Советский",
    "Ленинский",
    "Свердловский",
    "Кировский",
)

SUBURB_DISTRICT = "пригород"

# Города-спутники и посёлки, которые в объявлениях выдают себя за Красноярск.
DEFAULT_OTHER_CITIES: tuple[str, ...] = (
    "дивногорск",
    "сосновоборск",
    "железногорск",
    "емельяново",
    "солонцы",
    "березовка",
    "дрокино",
    "маганск",
    "куваршино",
)

STREET_MARKERS = ("ул", "улица", "пр", "проспект", "пер", "переулок", "ш", "шоссе")
MICRODISTRICT_MARKERS = ("мкр", "микрорайон")

# «за городом», «загородный» и другие намёки на пригород.
SUBURB_RE = re.compile(r"за городом|загород\w*|пригород\w*|вне города")


@dataclass(frozen=True)
class Place:
    district: str | None
    microdistrict: str | None
    street: str | None
    in_city: bool | None


def _normalize(text: str) -> str:
    low = " ".join(str(text or "").split()).lower().replace("ё", "е")
    return low.replace("\u00a0", " ")


def _word(word: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(word)}(?!\w)")


def _titled(value: str) -> str:
    return value[:1].upper() + value[1:] if value else value


def _district_stems() -> dict[re.Pattern[str], str]:
    """Район требует контекста: «Октябрьский р-н» или «в Октябрьском районе».

    Без маркера «Октябрьская улица» превращалась бы в Октябрьский район.
    """
    stems: dict[re.Pattern[str], str] = {}
    for name in DISTRICTS:
        low = name.lower()
        stem = low[:-2] if low.endswith(("ий", "ый")) else low
        patterns = (
            rf"(?<!\w){re.escape(stem)}\w*[\s,]*р-?н\b",
            rf"(?<!\w){re.escape(stem)}\w*[\s,]+район\w*",
            rf"район\w*[\s:,]+{re.escape(stem)}\w*",
            rf"р-?н[\s:,]+{re.escape(stem)}\w*",
        )
        stems[re.compile("|".join(patterns))] = name
    return stems


_DISTRICT_STEMS = _district_stems()

TOKEN_RE = re.compile(r"[a-zа-я0-9][a-zа-я0-9\-]*")
STREET_MARKER_WORDS = frozenset(STREET_MARKERS)
MICRODISTRICT_MARKER_WORDS = frozenset(MICRODISTRICT_MARKERS)


def _key(value: str) -> str:
    """Ключ словаря в том же виде, что и текст: нижний регистр, ё → е."""
    return " ".join(str(value).split()).lower().replace("ё", "е")


def _max_words(keys: Iterable[str]) -> int:
    return max((len(key.split()) for key in keys), default=1)


def _positional_matches(
    low: str, keys: Mapping[str, str]
) -> tuple[list[str], list[tuple[int, str]]]:
    """Найти ключи словаря в тексте по токенам, а не перебором всех ключей."""
    words = TOKEN_RE.findall(low)
    if not words:
        return words, []
    size = _max_words(keys)
    found: list[tuple[int, str]] = []
    for index in range(len(words)):
        for length in range(1, size + 1):
            if index + length > len(words):
                break
            candidate = " ".join(words[index : index + length])
            if candidate in keys:
                found.append((index, candidate))
    return words, found


def _followed_by_number(words: list[str], index: int, length: int) -> bool:
    position = index + length
    return position < len(words) and words[position][:1].isdigit()


def _pick(
    words: list[str],
    found: list[tuple[int, str]],
    markers: frozenset[str],
    *,
    loose: bool = False,
) -> str | None:
    """Сначала совпадение сразу после маркера («ул. Ленина»), потом самое длинное.

    Название из одного слова засчитывается без маркера только перед номером дома:
    «Семафорная, 335а» — адрес, «мира и добра» — пожелание.
    """
    after = [(index, key) for index, key in found if index > 0 and words[index - 1] in markers]
    if after:
        pool = after
    elif loose:
        pool = found
    else:
        pool = [
            (index, key)
            for index, key in found
            if len(key.split()) > 1 or _followed_by_number(words, index, len(key.split()))
        ]
    if not pool:
        return None
    return max(pool, key=lambda item: (len(item[1]), -item[0]))[1]


class GeoResolver:
    def __init__(
        self,
        streets: Mapping[str, str],
        microdistricts: Mapping[str, str],
        other_cities: Sequence[str] = DEFAULT_OTHER_CITIES,
    ) -> None:
        self.streets = {_key(key): value for key, value in streets.items()}
        self.microdistricts = {_key(key): value for key, value in microdistricts.items()}
        self.other_cities = tuple(_key(item) for item in other_cities)

    @classmethod
    def from_csv(
        cls,
        streets_csv: Path | str,
        microdistricts_csv: Path | str,
        other_cities: Sequence[str] = DEFAULT_OTHER_CITIES,
    ) -> "GeoResolver":
        return cls(
            streets=_read_csv(Path(streets_csv), "street"),
            microdistricts=_read_csv(Path(microdistricts_csv), "microdistrict"),
            other_cities=other_cities,
        )

    def resolve(self, text: str) -> Place:
        low = _normalize(text)

        district = self._explicit_district(low)
        words, micro_found = _positional_matches(low, self.microdistricts)
        _, street_found = _positional_matches(low, self.streets)
        microdistrict = _pick(words, micro_found, MICRODISTRICT_MARKER_WORDS, loose=True)
        street = _pick(words, street_found, STREET_MARKER_WORDS)

        is_suburb = bool(SUBURB_RE.search(low)) or any(
            _word(city).search(low) for city in self.other_cities
        )
        if is_suburb:
            return Place(
                district=SUBURB_DISTRICT,
                microdistrict=microdistrict,
                street=street,
                in_city=False,
            )

        if district is None and microdistrict is not None:
            district = self.microdistricts[microdistrict.lower()]
        if district is None and street is not None:
            district = self.streets[street.lower()]

        in_city = True if (district or microdistrict or street) else None
        return Place(
            district=district,
            microdistrict=_titled(microdistrict) if microdistrict else None,
            street=_titled(street) if street else None,
            in_city=in_city,
        )

    def _explicit_district(self, low: str) -> str | None:
        found = [
            (match.start(), name)
            for pattern, name in _DISTRICT_STEMS.items()
            if (match := pattern.search(low))
        ]
        return min(found)[1] if found else None


def _read_csv(path: Path, key_column: str) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        result: dict[str, str] = {}
        for row in reader:
            key = (row.get(key_column) or "").strip().lower()
            value = (row.get("district") or "").strip()
            if key and value:
                result[key] = value
        return result
