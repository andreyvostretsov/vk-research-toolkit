from __future__ import annotations

import re
from dataclasses import dataclass

from .profiles import RelevanceProfile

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


def score_relevance(
    name: str,
    category: str,
    description: str,
    query: str,
    profile: RelevanceProfile,
) -> RelevanceResult:
    """Score how likely a community matches the active research profile.

    This is deliberately a screening heuristic: it filters out obvious ads,
    restaurants, tourism and irrelevant places before the expensive VK API
    activity check. The final decision still needs a quick look at the posts.
    """
    name_n = normalize(name)
    category_n = normalize(category)
    description_n = normalize(description)
    text_n = f"{name_n} {category_n} {description_n}".strip()
    query_n = normalize(query)

    reasons: list[str] = []
    score = 0.0

    for marker in profile.wrong_place_markers:
        if marker.term in name_n and not any(stem in name_n for stem in marker.unless_any):
            return RelevanceResult(0, True, "не тот населённый пункт", ["не тот город"])

    for term in profile.exclude_terms:
        if _has_any(name_n, _variants(term)):
            return RelevanceResult(
                0,
                True,
                f"исключено по названию: {term}",
                [f"название содержит «{term}»"],
            )

    geo_name = any(stem in name_n for stem in profile.geo_stems)
    geo_text = any(stem in text_n for stem in profile.geo_stems)
    if geo_name:
        score += profile.geo_name_bonus
        reasons.append("регион в названии")
    elif geo_text:
        score += profile.geo_text_bonus
        reasons.append("регион в описании")
    else:
        topic_hint = any(term.term in text_n for term in profile.include_terms)
        penalty = profile.no_geo_penalty_with_include if topic_hint else profile.no_geo_penalty
        score -= penalty
        reasons.append("регион не найден")

    # A query such as "Тбилиси" is already rewarded by the geo block above.
    # Do not give every Tbilisi football club or restaurant a second bonus just
    # for repeating the city name.
    query_is_geo_only = query_n in profile.geo_query_terms
    if query_n and not query_is_geo_only:
        if query_n in name_n:
            score += profile.query_name_bonus
            reasons.append("запрос в названии")
        elif query_n in text_n:
            score += profile.query_text_bonus
            reasons.append("запрос в описании")
        for term in _tokens(query):
            if term in profile.geo_query_terms:
                continue
            variants = _variants(term)
            if _has_any(name_n, variants):
                score += profile.query_token_name_bonus
            elif _has_any(text_n, variants):
                score += profile.query_token_text_bonus

    positive_hits = 0
    for item in profile.include_terms:
        if item.term in name_n:
            score += item.weight
            positive_hits += 1
        elif item.term in description_n:
            score += max(2, item.weight // 2)
            positive_hits += 1
    if positive_hits:
        reasons.append(f"тематических слов: {positive_hits}")

    for item in profile.category_penalties:
        if item.term in category_n:
            score -= item.weight
            reasons.append(f"категория «{category}»")

    for item in profile.soft_penalties:
        if item.term in name_n:
            score -= item.weight
            reasons.append(f"название содержит «{item.term}»")
        elif item.term in description_n:
            score -= max(2, item.weight // 3)

    score = int(max(0, min(100, round(score))))
    if score < profile.min_score:
        reasons.append("низкая тематическая релевантность")
    return RelevanceResult(score, False, "; ".join(reasons), reasons)
