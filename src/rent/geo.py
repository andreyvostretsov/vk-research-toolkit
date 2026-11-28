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
    """Падежи: «в Центральном районе», «Октябрьский р-н» — отличаются окончанием."""
    stems: dict[re.Pattern[str], str] = {}
    for name in DISTRICTS:
        low = name.lower()
        stem = low[:-2] if low.endswith(("ий", "ый")) else low
        stems[re.compile(rf"(?<!\w){re.escape(stem)}\w*")] = name
    return stems


_DISTRICT_STEMS = _district_stems()


def _longest_match(low: str, keys: Iterable[str]) -> str | None:
    best: str | None = None
    for key in keys:
        if not key:
            continue
        if _word(key).search(low) and (best is None or len(key) > len(best)):
            best = key
    return best


def _after_marker(low: str, markers: Sequence[str], keys: Iterable[str]) -> str | None:
    """Улица или микрорайон, названные сразу после маркера («ул. Ленина»)."""
    best: str | None = None
    for key in keys:
        if not key:
            continue
        for marker in markers:
            if re.search(rf"(?<!\w){marker}\.?\s+{re.escape(key)}(?!\w)", low):
                if best is None or len(key) > len(best):
                    best = key
                break
    return best


class GeoResolver:
    def __init__(
        self,
        streets: Mapping[str, str],
        microdistricts: Mapping[str, str],
        other_cities: Sequence[str] = (),
    ) -> None:
        self.streets = {str(key).strip().lower(): value for key, value in streets.items()}
        self.microdistricts = {
            str(key).strip().lower(): value for key, value in microdistricts.items()
        }
        self.other_cities = tuple(str(item).strip().lower() for item in other_cities)

    @classmethod
    def from_csv(
        cls,
        streets_csv: Path | str,
        microdistricts_csv: Path | str,
        other_cities: Sequence[str] = (),
    ) -> "GeoResolver":
        return cls(
            streets=_read_csv(Path(streets_csv), "street"),
            microdistricts=_read_csv(Path(microdistricts_csv), "microdistrict"),
            other_cities=other_cities,
        )

    def resolve(self, text: str) -> Place:
        low = _normalize(text)

        district = self._explicit_district(low)
        microdistrict = self._microdistrict(low)
        street = self._street(low)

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
        found = [name for pattern, name in _DISTRICT_STEMS.items() if pattern.search(low)]
        return found[0] if found else None

    def _microdistrict(self, low: str) -> str | None:
        keys = self.microdistricts.keys()
        return _after_marker(low, MICRODISTRICT_MARKERS, keys) or _longest_match(low, keys)

    def _street(self, low: str) -> str | None:
        keys = self.streets.keys()
        return _after_marker(low, STREET_MARKERS, keys) or _longest_match(low, keys)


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
