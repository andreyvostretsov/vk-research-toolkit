"""Разбор текста объявления об аренде: цена, метраж, комнатность и признаки.

Правила — регулярные выражения плюс валидация диапазонов; машинное обучение не
используется. Порядок важен: сначала вырезаются телефоны, потом находятся
метраж и комнатность (их числа не должны попасть в цену), и только затем
разбираются денежные суммы.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PARSE_VERSION = "1"

# Диапазон, в котором сумма без маркера периода считается месячной ставкой.
INFERRED_MONTHLY_MIN = 5000.0
INFERRED_MONTHLY_MAX = 200000.0
# Нижняя граница суточной ставки: дешевле сутки в Красноярске не сдают.
DAILY_MIN = 500.0
# Насколько далеко от числа может стоять маркер периода.
MARKER_DISTANCE = 12
# Насколько близко должен стоять маркер «это не цена квартиры».
SIDE_AMOUNT_DISTANCE = 20
# «Цена», «аренда», «сдам» рядом с числом — сильнее любого маркера периода.
INTENT_DISTANCE = 12
INTENT_RE = re.compile(
    r"цен\w*|стоимост\w*|аренд\w*|сдам\w*|сдает\w*|сдать\w*|сдаем\w*"
)

PHONE_RE = re.compile(
    r"(?:\+7|[78])[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-()]*\d{2}[\s\-()]*\d{2}"
)

AREA_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*"
    r"(?:кв[.\s]*[/]?\s*метр\w*|квадрат\w*|кв[.\s]*[/]?\s*м\b|м\s*[²2^]|м\b)"
)

ROOMS_NUMERIC_RES = (
    re.compile(r"(?<!\d)(\d)\s*-\s*к(?:омн\w*)?\b"),
    re.compile(r"(?<!\d)(\d)\s*-?\s*х?\s*комнатн\w*"),
    re.compile(r"(?<!\d)(\d)\s*комн\.?\b"),
    re.compile(r"(?<!\d)(\d)\s*к\s*квартир\w*"),
)

ROOMS_WORD_RES = (
    (re.compile(r"гостинк\w*|квартир\w*-\s*студи\w*|студи\w*"), 0),
    (re.compile(r"однушк\w*|однокомнатн\w*"), 1),
    (re.compile(r"двушк\w*|двухкомнатн\w*"), 2),
    (re.compile(r"трешк\w*|трехкомнатн\w*"), 3),
    (re.compile(r"четырешк\w*|четырехкомнатн\w*"), 4),
    (re.compile(r"пятикомнатн\w*|пятерк\w*"), 5),
)
ROOM_SEGMENT_RE = re.compile(r"\bкомнат(?:а|у|ы|ой|ку|ке|ки)\b")
KITCHEN_BEFORE_RE = re.compile(r"кухн\w*[\s\-–—]*$")

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?(?:[ \u00a0]\d{3})*")

UNIT_RE = re.compile(r"\s*(тыс\w*|млн\w*|к\b|к\.|₽|руб\w*|р\.|р\b|%|процент\w*)")

DAILY_MARKER_RE = re.compile(
    r"посуточ\w*|на сутки|за сутки|в сутки|сутки|сут\.|/сут|ночь|ночей|суток"
)
MONTHLY_MARKER_RE = re.compile(
    r"в месяц|за месяц|на месяц|помесячно|месяц\w*|мес\.|длительн\w*|долгосрочн\w*"
)
# Числа рядом с этими словами — залог, коммуналка или интернет, а не ставка.
SIDE_AMOUNT_RE = re.compile(r"залог\w*|депозит\w*|коммуналк\w*|коммунальн\w*|свет\b|вода\b|интернет\w*")
# После числа стоят только залог и депозит; «+ коммуналка» относится к ставке.
SIDE_AMOUNT_AFTER_RE = re.compile(r"залог\w*|депозит\w*")
SIDE_AMOUNT_AFTER_DISTANCE = 8

UTILITIES_RE = re.compile(
    r"вс[её]\s+включен\w*|все\s+вкл\b|коммуналк\w*\s+(?:включен\w*|входит|включена)"
    r"|коммунальн\w*\s+(?:платеж\w*\s+)?включен\w*|коммуналка включена"
    r"|коммуналк\w* входит"
)
DEPOSIT_RE = re.compile(r"залог\w*|депозит\w*|залогов\w*")
OWNER_RE = re.compile(
    r"собственник\w*|собственниц\w*|хозяин\w*|от хозяина|без посредник\w*"
    r"|без агентств\w*|не агентство|не риелтор|не риэлтор"
)
AGENT_RE = re.compile(r"агентств\w*|риелтор\w*|риэлтор\w*|комисси\w*|комиссия")
COMMERCIAL_RE = re.compile(
    # Коммерция — это предложение нежилого, а не «рядом магазины и садик».
    r"(?:сдам|сдаю|сдается|сдаётся|сдать|аренда|сниму|ищу)\s+"
    r"(?:срочно\s+|недорого\s+)?"
    r"(?:офис\w*|помещени\w*|склад\w*|гараж\w*|магазин\w*|салон\w*|кафе|торгов\w*)"
    r"|коммерческ\w*|нежил\w*|торгов\w* площадь|производственн\w* помещени\w*"
    r"|помещение под"
)
SALE_RE = re.compile(r"продам\b|продаю\b|продажа|продается|продаётся|продаются|купить")
DEMAND_RE = re.compile(
    r"сниму\b|снимем\b|снимаю\b|снимаем\b|снимает\b|снимет\b"
    r"|ищу\s+(?:квартир\w*|жил\w*|студи\w*|дом\w*)|нужна\s+(?:квартир\w*|студи\w*)"
    r"|подберу\b"
)


@dataclass(frozen=True)
class ParsedAd:
    price_rub: float | None
    price_raw: str
    price_kind: str
    price_inferred: bool
    price_daily_rub: float | None
    area_m2: float | None
    rooms: int | None
    segment: str
    is_daily: bool
    utilities_included: bool
    deposit: bool
    owner_claim: bool
    agent_claim: bool
    is_commercial: bool
    is_sale: bool
    is_demand: bool
    parse_confidence: str


@dataclass(frozen=True)
class _Candidate:
    value: float
    start: int
    end: int
    raw: str
    mark: str | None
    distance: int
    side: bool = False
    intent: int = INTENT_DISTANCE + 1


def _normalize(text: str) -> str:
    low = " ".join(str(text or "").split()).lower().replace("ё", "е")
    low = low.replace("\u00a0", " ").replace("\u2009", " ")
    return PHONE_RE.sub(" ", low)


def _number(token: str) -> float:
    raw = token.strip()
    if " " in raw:
        return float(raw.replace(" ", ""))
    for separator in (",", "."):
        if separator in raw:
            left, _, right = raw.partition(separator)
            if len(right) == 3:
                return float(left + right)
            return float(raw.replace(",", "."))
    return float(raw)


def _find_area(low: str, area_min: float, area_max: float) -> tuple[float | None, list[tuple[int, int]]]:
    spans: list[tuple[int, int]] = []
    area: float | None = None
    for match in AREA_RE.finditer(low):
        spans.append((match.start(1), match.end()))
        try:
            value = _number(match.group(1))
        except ValueError:
            continue
        # «Кухня-9м» — это площадь кухни, а не квартиры. Но «мебель на кухне, 18 кв.м» — площадь.
        prefix = low[max(0, match.start() - 12) : match.start()]
        if KITCHEN_BEFORE_RE.search(prefix):
            continue
        if area is None and area_min <= value <= area_max:
            area = value
    return area, spans


def _find_rooms(low: str) -> tuple[int | None, tuple[int, int] | None]:
    """Комнатность по самому раннему упоминанию: тип жилья в начале объявления важнее."""
    candidates: list[tuple[int, int, int]] = []
    for pattern in ROOMS_NUMERIC_RES:
        match = pattern.search(low)
        if match:
            candidates.append((match.start(), int(match.group(1)), match.end()))
    for pattern, value in ROOMS_WORD_RES:
        match = pattern.search(low)
        if match:
            candidates.append((match.start(), value, match.end()))
    match = ROOM_SEGMENT_RE.search(low)
    if match:
        candidates.append((match.start(), -1, match.end()))
    if not candidates:
        return None, None
    start, value, end = min(candidates)
    return value, (start, end)


def _overlaps(span: tuple[int, int], spans: list[tuple[int, int]]) -> bool:
    start, end = span
    return any(start < other_end and other_start < end for other_start, other_end in spans)


def _markers(low: str) -> list[tuple[int, int, str]]:
    markers: list[tuple[int, int, str]] = []
    for pattern, kind in ((MONTHLY_MARKER_RE, "monthly"), (DAILY_MARKER_RE, "daily")):
        for match in pattern.finditer(low):
            markers.append((match.start(), match.end(), kind))
    return markers


def _nearest_mark(
    start: int, end: int, markers: list[tuple[int, int, str]]
) -> tuple[str | None, int]:
    best: tuple[str | None, int] = (None, MARKER_DISTANCE + 1)
    for marker_start, marker_end, kind in markers:
        if start < marker_end and marker_start < end:
            distance = 0
        else:
            distance = min(abs(start - marker_end), abs(marker_start - end))
        if distance < best[1]:
            best = (kind, distance)
    return best


def _nearest_span_distance(
    start: int, end: int, spans: list[tuple[int, int]]
) -> int:
    best = INTENT_DISTANCE + 1
    for span_start, span_end in spans:
        if start < span_end and span_start < end:
            distance = 0
        else:
            distance = min(abs(start - span_end), abs(span_start - end))
        best = min(best, distance)
    return best


def _intent_spans(low: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in INTENT_RE.finditer(low)]


def _is_side_amount(low: str, start: int, end: int) -> bool:
    prefix = low[max(0, start - SIDE_AMOUNT_DISTANCE) : start]
    if SIDE_AMOUNT_RE.search(prefix):
        return True
    suffix = low[end : end + SIDE_AMOUNT_AFTER_DISTANCE]
    return bool(SIDE_AMOUNT_AFTER_RE.search(suffix))


def _price_candidates(
    low: str, excluded: list[tuple[int, int]], markers: list[tuple[int, int, str]]
) -> list[_Candidate]:
    candidates: list[_Candidate] = []
    intents = _intent_spans(low)
    for match in NUMBER_RE.finditer(low):
        spot = (match.start(), match.end())
        if _overlaps(spot, excluded):
            continue
        try:
            value = _number(match.group(0))
        except ValueError:
            continue
        unit = UNIT_RE.match(low, match.end())
        raw = match.group(0)
        if unit:
            suffix = unit.group(1)
            raw = low[match.start() : unit.end()]
            if suffix.startswith("тыс") or suffix.startswith("к"):
                value *= 1000
            elif suffix.startswith("млн"):
                value *= 1_000_000
            elif suffix.startswith("%") or suffix.startswith("процент"):
                continue
        mark, distance = _nearest_mark(match.start(), match.end(), markers)
        candidates.append(
            _Candidate(
                value=value,
                start=match.start(),
                end=match.end(),
                raw=raw.strip(),
                mark=mark if distance <= MARKER_DISTANCE else None,
                distance=distance,
                side=_is_side_amount(low, match.start(), match.end()),
                intent=_nearest_span_distance(match.start(), match.end(), intents),
            )
        )
    return candidates


def _has_flag(low: str, pattern: re.Pattern[str], negations: tuple[str, ...] = ()) -> bool:
    for match in pattern.finditer(low):
        prefix = low[max(0, match.start() - 5) : match.start()]
        if any(prefix.endswith(negation) for negation in negations if negation):
            continue
        return True
    return False


def _best(candidates: list[_Candidate]) -> _Candidate:
    """Лучшая сумма: без «залоговых» чисел, если такие есть, иначе любая."""
    clean = [item for item in candidates if not item.side]
    return min(clean or candidates, key=lambda item: (item.distance, item.start))


NEGATED_DAILY_RE = re.compile(r"посуточно\s+не\b|не\s+посуточно|не\s+сдаю\s+посуточно|без\s+посуточн\w*")


def _daily_flag(low: str, price_kind: str) -> bool:
    if price_kind == "daily":
        return True
    if NEGATED_DAILY_RE.search(low):
        return False
    return bool(DAILY_MARKER_RE.search(low))


def parse_ad(
    text: str,
    *,
    monthly_min: int = 3000,
    monthly_max: int = 500000,
    daily_max: int = 15000,
    area_min: float = 8.0,
    area_max: float = 300.0,
) -> ParsedAd:
    """Разобрать текст объявления. Никогда не падает: неизвестное остаётся пустым."""
    low = _normalize(text)
    area, area_spans = _find_area(low, area_min, area_max)
    rooms, rooms_span = _find_rooms(low)
    excluded = list(area_spans)
    if rooms_span:
        excluded.append(rooms_span)

    markers = _markers(low)
    candidates = _price_candidates(low, excluded, markers)

    monthly = [c for c in candidates if c.mark == "monthly" and monthly_min <= c.value <= monthly_max]
    daily = [c for c in candidates if c.mark == "daily" and DAILY_MIN <= c.value <= daily_max]

    price_rub: float | None = None
    price_daily_rub: float | None = None
    price_kind = "unknown"
    price_inferred = False
    price_raw = ""

    # Сумма рядом с «цена», «аренда», «сдам» важнее маркера периода: в объявлении
    # бывает «Цена: 19000 … скидка 7000р за 11й месяц».
    strong = [
        c
        for c in candidates
        if not c.side and c.intent <= INTENT_DISTANCE and monthly_min <= c.value <= monthly_max
    ]

    if strong:
        chosen = min(strong, key=lambda item: (item.mark != "monthly", item.intent, item.start))
        price_raw = chosen.raw
        if chosen.mark == "daily" and DAILY_MIN <= chosen.value <= daily_max:
            price_daily_rub = chosen.value
            price_kind = "daily"
            monthly_side = [
                c
                for c in strong
                if c is not chosen and c.mark != "daily" and monthly_min <= c.value <= monthly_max
            ]
            if monthly_side:
                price_rub = min(monthly_side, key=lambda item: item.intent).value
                price_kind = "monthly"
                price_inferred = True
        elif chosen.mark == "daily":
            # «20 000 в сутки» при суточном диапазоне 500–15 000 — это месячная ставка.
            price_rub = chosen.value
            price_kind = "monthly"
            price_inferred = True
            if daily:
                price_daily_rub = _best(daily).value
        else:
            price_rub = chosen.value
            price_kind = "monthly"
            price_inferred = chosen.mark != "monthly"
            if daily:
                price_daily_rub = _best(daily).value
    elif monthly:
        chosen = _best(monthly)
        price_rub = chosen.value
        price_raw = chosen.raw
        price_kind = "monthly"
        if daily:
            price_daily_rub = _best(daily).value
    elif daily:
        chosen = _best(daily)
        price_daily_rub = chosen.value
        price_raw = chosen.raw
        price_kind = "daily"
    else:
        unmarked = [
            c for c in candidates if c.mark is None and INFERRED_MONTHLY_MIN <= c.value <= INFERRED_MONTHLY_MAX
        ]
        if unmarked:
            clean = [c for c in unmarked if not c.side]
            chosen = min(clean or unmarked, key=lambda item: item.start)
            price_rub = chosen.value
            price_raw = chosen.raw
            price_kind = "monthly"
            price_inferred = True

    segment = "unknown"
    if rooms == -1:
        segment = "room"
    elif rooms is not None or re.search(r"квартир\w*", low):
        segment = "apartment"

    has_price = price_rub is not None or price_daily_rub is not None
    if has_price and area is not None and rooms is not None:
        confidence = "high"
    elif has_price and (area is not None or rooms is not None):
        confidence = "medium"
    else:
        confidence = "low"

    return ParsedAd(
        price_rub=price_rub,
        price_raw=price_raw,
        price_kind=price_kind,
        price_inferred=price_inferred,
        price_daily_rub=price_daily_rub,
        area_m2=area,
        rooms=rooms,
        segment=segment,
        is_daily=_daily_flag(low, price_kind),
        utilities_included=bool(UTILITIES_RE.search(low)),
        deposit=_has_flag(low, DEPOSIT_RE, ("без ", "не ")),
        owner_claim=_has_flag(low, OWNER_RE, ("не ",)),
        agent_claim=_has_flag(low, AGENT_RE, ("не ", "без ")),
        is_commercial=bool(COMMERCIAL_RE.search(low)),
        is_sale=_has_flag(low, SALE_RE, ("не ",)),
        is_demand=bool(DEMAND_RE.search(low)),
        parse_confidence=confidence,
    )
