"""Аудит разбора 200 объявлений: сверка полей с независимым чтением шаблона.

Скрипт не входит в конвейер: он нужен один раз, чтобы получить `audit_errors`
для `quality.json` и поймать систематические ошибки разбора. Проверка
независимая от `parse_ad`: цена, метраж, комнатность и район читаются
шаблонными выражениями этого формата объявлений.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

OUT = Path("projects/krasnoyarsk_rent/data/rent/out")

DISTRICTS = (
    "Центральный",
    "Железнодорожный",
    "Октябрьский",
    "Советский",
    "Ленинский",
    "Свердловский",
    "Кировский",
)

PRICE_RE = re.compile(r"(?:Цена|Аренда|Стоимость)\s*:?\s*(\d{3,6})", re.IGNORECASE)
AREA_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:м²|м2|кв\.?\s*м|кв/м)", re.IGNORECASE)
ROOMS_RE = re.compile(r"(\d)\s*-?\s*комнатн", re.IGNORECASE)
DISTRICT_RE = re.compile("(" + "|".join(DISTRICTS) + r")\w*\s+р-?н")


def template_expectations(text: str) -> dict[str, object]:
    text = str(text)
    price = PRICE_RE.search(text)
    area = AREA_RE.search(text.split("Цена")[0])
    rooms = ROOMS_RE.search(text)
    district = DISTRICT_RE.search(text)
    expected: dict[str, object] = {}
    if price:
        expected["price_rub"] = float(price.group(1))
    if area:
        expected["area_m2"] = float(area.group(1).replace(",", "."))
    if rooms:
        expected["rooms"] = int(rooms.group(1))
    elif re.search(r"студи", text, re.IGNORECASE):
        expected["rooms"] = 0
    elif re.search(r"\bкомната\b|\bкомнату\b", text, re.IGNORECASE):
        expected["rooms"] = -1
    if district:
        expected["district"] = district.group(1)
    return expected


def main() -> int:
    ads = pd.read_csv(OUT / "ads.csv", low_memory=False)
    sample = ads.sample(n=min(200, len(ads)), random_state=20261128).copy()
    rows = []
    errors = {field: 0 for field in ("price_rub", "area_m2", "rooms", "district")}
    checked = {field: 0 for field in errors}
    for _, ad in sample.iterrows():
        expected = template_expectations(ad["text"])
        mismatches = {}
        for field, value in expected.items():
            actual = ad[field]
            checked[field] += 1
            if pd.isna(actual) or actual != value:
                mismatches[field] = f"{actual!r} != {value!r}"
                errors[field] += 1
        rows.append(
            {
                "post_id": ad["post_id"],
                "date": ad["date"],
                "text": str(ad["text"])[:300],
                "price_rub": ad["price_rub"],
                "area_m2": ad["area_m2"],
                "rooms": ad["rooms"],
                "district": ad["district"],
                "mismatches": json.dumps(mismatches, ensure_ascii=False) if mismatches else "",
            }
        )
    audit = pd.DataFrame(rows)
    audit.to_csv(OUT / "audit.csv", index=False, encoding="utf-8")
    shares = {field: (errors[field] / checked[field] if checked[field] else None) for field in errors}
    print("проверено", len(sample))
    print("доли ошибок:", json.dumps(shares, ensure_ascii=False))
    print("строк с расхождениями:", int((audit["mismatches"] != "").sum()))
    (OUT / "audit_errors.json").write_text(
        json.dumps({"sample": len(sample), "checked": checked, "errors": errors, "shares": shares},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
