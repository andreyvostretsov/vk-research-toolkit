from __future__ import annotations

import re
from dataclasses import dataclass

STOPWORDS = {
    "в",
    "во",
    "на",
    "и",
    "с",
    "со",
    "по",
    "для",
    "как",
    "что",
    "где",
    "кто",
    "это",
    "мой",
    "моя",
    "мое",
    "мы",
    "вы",
    "они",
}

GEO_QUERY_WORDS = {
    "тбилиси",
    "грузия",
    "грузии",
    "батуми",
    "кутаиси",
    "рустави",
    "кобулети",
    "телави",
    "мцхета",
    "боржоми",
    "сигнахи",
}

GEO_STEMS = (
    "тбилис",
    "грузи",
    "батум",
    "кутаис",
    "рустави",
    "кобулет",
    "телави",
    "мцхета",
    "боржоми",
    "сигнахи",
    "гураул",
    "анакли",
    "поти",
    "зугдиди",
)

HARD_EXCLUDE_NAME = (
    "ресторан",
    "кафе",
    "доставк",
    "кухн",
    "барахолк",
    "аренд",
    "недвижим",
    "квартир",
    "экскурс",
    "трансфер",
    "такси",
    "перевозк",
    "вакансии",
    "гостиниц",
    "отель",
    "прокат",
    "фотограф",
    "свадьб",
    "косметолог",
    "стилист",
    "магазин",
    "оптов",
    "распродаж",
    "ремонт",
    "кредит",
    "займ",
    "инвестиц",
    "стоматолог",
    "туроператор",
    "конкурс",
    "розыгрыш",
)

SOFT_NEGATIVE = (
    ("туризм", 15),
    ("путешеств", 12),
    ("экскурс", 15),
    ("новости", 8),
    ("объявлен", 10),
    ("знакомств", 10),
    ("работа", 5),
    ("вакансии", 12),
    ("животн", 12),
    ("юмор", 12),
    ("игры", 10),
    ("спорт", 8),
    ("музык", 8),
    ("кино", 8),
    ("рецепт", 12),
    ("кухн", 12),
    ("ресторан", 15),
    ("кафе", 15),
    ("аренд", 15),
    ("недвижим", 15),
    ("квартир", 12),
    ("барахолк", 15),
)

POSITIVE = (
    ("релок", 15),
    ("переезд", 15),
    ("эмигр", 12),
    ("мигр", 8),
    ("жизн", 8),
    ("общен", 10),
    ("чат", 8),
    ("форум", 8),
    ("помощ", 8),
    ("вопрос", 6),
    ("совет", 5),
    ("сосед", 8),
    ("мам", 6),
    ("родител", 6),
    ("дет", 4),
    ("школ", 4),
    ("садик", 5),
    ("адаптац", 10),
    ("внж", 8),
    ("легализ", 8),
    ("документ", 5),
    ("русск", 6),
    ("подслушано", 10),
    ("диаспор", 6),
    ("бежен", 8),
)

CATEGORY_NEGATIVE = (
    ("туризм", 10),
    ("путешеств", 8),
    ("кафе", 25),
    ("ресторан", 25),
    ("объявлен", 20),
    ("недвижим", 25),
    ("работа", 8),
    ("знакомств", 15),
    ("новости", 8),
    ("животн", 20),
    ("юмор", 15),
    ("игры", 15),
    ("спорт", 10),
    ("футбол", 20),
    ("хоккей", 20),
    ("баскетбол", 20),
    ("музык", 10),
    ("кино", 10),
    ("истори", 8),
)


@dataclass
class RelevanceResult:
    score: int
    excluded: bool
    reasons: str
    reasons_list: list[str]


def normalize(text: str) -> str:
    value = text.lower().replace("ё", "е")
    value = re.sub(r"[^a-zа-я0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _tokens(text: str) -> list[str]:
    return [token for token in normalize(text).split() if len(token) >= 3 and token not in STOPWORDS]


def _variants(term: str) -> set[str]:
    variants = {term}
    if len(term) >= 6:
        variants.add(term[:5])
    if len(term) >= 9:
        variants.add(term[:7])
    return variants


def _has_any(text: str, variants: set[str]) -> bool:
    return any(variant in text for variant in variants)


def score_relevance(name: str, category: str, description: str, query: str) -> RelevanceResult:
    """Score how likely a community is to contain migration/adaptation discussion.

    This is deliberately a screening heuristic: it filters out obvious ads,
    restaurants, tourism and irrelevant cities before the expensive VK API
    activity check. The final decision still needs a quick look at the posts.
    """
    name_n = normalize(name)
    category_n = normalize(category)
    description_n = normalize(description)
    text_n = f"{name_n} {category_n} {description_n}".strip()
    query_n = normalize(query)

    reasons: list[str] = []
    score = 0.0

    if "тбилисск" in name_n and "грузи" not in name_n:
        return RelevanceResult(0, True, "станица Тбилисская, а не Грузия", ["не тот город"])

    for term in HARD_EXCLUDE_NAME:
        if term in name_n:
            return RelevanceResult(
                0,
                True,
                f"исключено по названию: {term}",
                [f"название содержит «{term}»"],
            )

    geo_name = any(stem in name_n for stem in GEO_STEMS)
    geo_text = any(stem in text_n for stem in GEO_STEMS)
    if geo_name:
        score += 25
        reasons.append("регион в названии")
    elif geo_text:
        score += 15
        reasons.append("регион в описании")
    else:
        migration_hint = any(term in text_n for term in ("релок", "переезд", "эмигр", "мигр"))
        score -= 10 if migration_hint else 25
        reasons.append("регион не найден")

    # A query such as "Тбилиси" is already rewarded by the geo block above.
    # Do not give every Tbilisi football club or restaurant a second bonus just
    # for repeating the city name.
    query_is_geo_only = query_n in GEO_QUERY_WORDS
    if query_n and not query_is_geo_only:
        if query_n in name_n:
            score += 25
            reasons.append("запрос в названии")
        elif query_n in text_n:
            score += 10
            reasons.append("запрос в описании")
        for term in _tokens(query):
            if term in GEO_QUERY_WORDS:
                continue
            variants = _variants(term)
            if _has_any(name_n, variants):
                score += 6
            elif _has_any(text_n, variants):
                score += 2

    positive_hits = 0
    for term, weight in POSITIVE:
        if term in name_n:
            score += weight
            positive_hits += 1
        elif term in description_n:
            score += max(2, weight // 2)
            positive_hits += 1
    if positive_hits:
        reasons.append(f"тематических слов: {positive_hits}")

    for term, penalty in CATEGORY_NEGATIVE:
        if term in category_n:
            score -= penalty
            reasons.append(f"категория «{category}»")

    for term, penalty in SOFT_NEGATIVE:
        if term in name_n:
            score -= penalty
            reasons.append(f"название содержит «{term}»")
        elif term in description_n:
            score -= max(2, penalty // 3)

    score = int(max(0, min(100, round(score))))
    if score < 25:
        reasons.append("низкая тематическая релевантность")
    return RelevanceResult(score, False, "; ".join(reasons), reasons)
