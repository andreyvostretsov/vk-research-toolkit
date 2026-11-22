from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ProfileError(ValueError):
    """Raised when a research profile cannot be loaded or is inconsistent."""


def _load_yaml(path: Path) -> dict[str, Any]:
    target = Path(path)
    if not target.exists():
        raise ProfileError(f"{target}: not found")
    try:
        raw = yaml.safe_load(target.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ProfileError(f"{target}: invalid YAML: {exc}") from exc
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ProfileError(f"{target}: expected a YAML mapping")
    return raw


def _strings(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise ProfileError("expected a list of strings")
    return tuple(str(item) for item in value)


def _weighted_terms(path: Path, key: str, value: Any) -> tuple["WeightedTerm", ...]:
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        raise ProfileError(f"{path}: {key} must be a list of [term, weight] pairs")
    terms: list[WeightedTerm] = []
    for item in value:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            term, weight = item
        elif isinstance(item, dict) and "term" in item:
            term, weight = item["term"], item.get("weight", 0)
        else:
            raise ProfileError(f"{path}: {key} entries must be [term, weight]")
        try:
            terms.append(WeightedTerm(str(term), int(weight)))
        except (TypeError, ValueError) as exc:
            raise ProfileError(f"{path}: invalid weight for {term!r}") from exc
    return tuple(terms)


@dataclass(frozen=True)
class WeightedTerm:
    term: str
    weight: int


@dataclass(frozen=True)
class WrongPlaceMarker:
    term: str
    unless_any: tuple[str, ...] = ()


@dataclass(frozen=True)
class RelevanceProfile:
    include_terms: tuple[WeightedTerm, ...] = ()
    exclude_terms: tuple[str, ...] = ()
    geo_stems: tuple[str, ...] = ()
    geo_query_terms: frozenset[str] = frozenset()
    category_penalties: tuple[WeightedTerm, ...] = ()
    soft_penalties: tuple[WeightedTerm, ...] = ()
    wrong_place_markers: tuple[WrongPlaceMarker, ...] = ()
    geo_name_bonus: int = 25
    geo_text_bonus: int = 15
    no_geo_penalty: int = 25
    no_geo_penalty_with_include: int = 10
    query_name_bonus: int = 25
    query_text_bonus: int = 10
    query_token_name_bonus: int = 6
    query_token_text_bonus: int = 2
    min_score: int = 25

    @classmethod
    def from_yaml(cls, path: Path) -> "RelevanceProfile":
        target = Path(path)
        data = _load_yaml(target)
        markers: list[WrongPlaceMarker] = []
        raw_markers = data.get("wrong_place_markers") or []
        if not isinstance(raw_markers, (list, tuple)):
            raise ProfileError(f"{target}: wrong_place_markers must be a list")
        for item in raw_markers:
            if not isinstance(item, dict) or "term" not in item:
                raise ProfileError(f"{target}: wrong_place_markers entries need a term")
            markers.append(
                WrongPlaceMarker(
                    term=str(item["term"]),
                    unless_any=_strings(item.get("unless_any")),
                )
            )
        return cls(
            include_terms=_weighted_terms(target, "include", data.get("include")),
            exclude_terms=_strings(data.get("exclude")),
            geo_stems=_strings(data.get("geo_stems")),
            geo_query_terms=frozenset(_strings(data.get("geo_query_terms"))),
            category_penalties=_weighted_terms(
                target, "category_penalties", data.get("category_penalties")
            ),
            soft_penalties=_weighted_terms(target, "soft_penalties", data.get("soft_penalties")),
            wrong_place_markers=tuple(markers),
            geo_name_bonus=int(data.get("geo_name_bonus", 25)),
            geo_text_bonus=int(data.get("geo_text_bonus", 15)),
            no_geo_penalty=int(data.get("no_geo_penalty", 25)),
            no_geo_penalty_with_include=int(data.get("no_geo_penalty_with_include", 10)),
            query_name_bonus=int(data.get("query_name_bonus", 25)),
            query_text_bonus=int(data.get("query_text_bonus", 10)),
            query_token_name_bonus=int(data.get("query_token_name_bonus", 6)),
            query_token_text_bonus=int(data.get("query_token_text_bonus", 2)),
            min_score=int(data.get("min_score", 25)),
        )


@dataclass(frozen=True)
class LabelSet:
    name: str
    labels: tuple[str, ...]
    keywords: dict[str, tuple[str, ...]]
    default: str = "other"

    @classmethod
    def from_yaml(cls, path: Path) -> "LabelSet":
        target = Path(path)
        data = _load_yaml(target)
        name = str(data.get("name") or "").strip()
        if not name:
            raise ProfileError(f"{target}: name is required")
        raw_labels = data.get("labels")
        if not isinstance(raw_labels, dict) or not raw_labels:
            raise ProfileError(f"{target}: labels must be a non-empty mapping")
        labels = tuple(str(label) for label in raw_labels)
        keywords: dict[str, tuple[str, ...]] = {}
        for label, values in raw_labels.items():
            keywords[str(label)] = _strings(values)
        default = str(data.get("default", "other"))
        return cls(name=name, labels=labels, keywords=keywords, default=default)


@dataclass(frozen=True)
class GazetteerEntry:
    name: str
    type: str | None
    parent: str | None
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Gazetteer:
    entries: tuple[GazetteerEntry, ...] = ()

    @classmethod
    def from_yaml(cls, path: Path) -> "Gazetteer":
        target = Path(path)
        data = _load_yaml(target)
        raw_entities = data.get("entities")
        if not isinstance(raw_entities, dict) or not raw_entities:
            raise ProfileError(f"{target}: entities must be a non-empty mapping")
        entries: list[GazetteerEntry] = []
        for name, values in raw_entities.items():
            if not isinstance(values, dict):
                raise ProfileError(f"{target}: entity {name!r} must be a mapping")
            aliases = _strings(values.get("aliases"))
            if not aliases:
                raise ProfileError(f"{target}: entity {name!r} has no aliases")
            entries.append(
                GazetteerEntry(
                    name=str(name),
                    type=str(values["type"]) if values.get("type") else None,
                    parent=str(values["parent"]) if values.get("parent") else None,
                    aliases=aliases,
                )
            )
        return cls(entries=tuple(entries))

    def by_name(self, name: str) -> GazetteerEntry | None:
        for entry in self.entries:
            if entry.name == name:
                return entry
        return None


@dataclass(frozen=True)
class SentimentLexicon:
    positive: frozenset[str] = frozenset()
    negative: frozenset[str] = frozenset()

    @classmethod
    def from_yaml(cls, path: Path) -> "SentimentLexicon":
        target = Path(path)
        data = _load_yaml(target)
        return cls(
            positive=frozenset(_strings(data.get("positive"))),
            negative=frozenset(_strings(data.get("negative"))),
        )
