from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .analysis import KNOWN_ANALYSES
from .profiles import (
    Gazetteer,
    LabelSet,
    ProfileError,
    RelevanceProfile,
    SentimentLexicon,
    _load_yaml,
    _strings,
)
from .stages import KNOWN_STAGES

LABEL_ANALYSES = frozenset({"label_distribution", "label_temporal", "label_by_group"})
ENTITY_ANALYSES = frozenset(
    {"entity_frequency", "entity_by_group", "entity_sentiment", "entity_topics"}
)


def _resolve(root: Path, value: Any, default: str) -> Path:
    raw = value if value not in (None, "") else default
    path = Path(str(raw)).expanduser()
    return path if path.is_absolute() else root / path


def _load_profile(root: Path, data: dict[str, Any], key: str, loader):
    raw = data.get(key)
    if raw in (None, ""):
        return None
    return loader(_resolve(root, raw, str(raw)))


@dataclass(frozen=True)
class ProjectProfile:
    name: str
    root: Path
    timezone: str
    languages: tuple[str, ...]
    queries: tuple[str, ...]
    groups: tuple[str, ...]
    city: str | None
    city_id: int | None
    input_csv: Path
    output_dir: Path
    raw_dir: Path
    reports_dir: Path
    relevance: RelevanceProfile | None
    labels: LabelSet | None
    gazetteer: Gazetteer | None
    sentiment: SentimentLexicon | None
    enrichment: tuple[str, ...]
    analysis: tuple[str, ...]
    runtime: dict[str, Any]

    @classmethod
    def from_yaml(cls, path: Path) -> "ProjectProfile":
        target = Path(path)
        data = _load_yaml(target)
        root = target.parent.resolve()

        name = str(data.get("name") or "").strip()
        if not name:
            raise ProfileError(f"{target}: name is required")

        timezone_name = str(data.get("timezone", "UTC"))
        try:
            ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ProfileError(f"{target}: unknown timezone: {timezone_name!r}") from exc

        analysis = _strings(data.get("analysis"))
        unknown_analysis = [name for name in analysis if name not in KNOWN_ANALYSES]
        if unknown_analysis:
            raise ProfileError(
                f"{target}: unknown analysis: {', '.join(unknown_analysis)}"
            )

        enrichment = _strings(data.get("enrichment") or ["topics"])
        unknown = [stage for stage in enrichment if stage not in KNOWN_STAGES]
        if unknown:
            raise ProfileError(
                f"{target}: unknown enrichment stage(s): {', '.join(unknown)}"
            )
        if "topics" not in enrichment:
            raise ProfileError(f"{target}: enrichment must include topics")

        labels = _load_profile(root, data, "labels", LabelSet.from_yaml)
        gazetteer = _load_profile(root, data, "gazetteer", Gazetteer.from_yaml)
        relevance = _load_profile(root, data, "relevance", RelevanceProfile.from_yaml)
        sentiment = _load_profile(root, data, "sentiment", SentimentLexicon.from_yaml)

        if "labels" in enrichment and labels is None:
            raise ProfileError(f"{target}: labels stage requires a labels profile")
        if "entities" in enrichment and gazetteer is None:
            raise ProfileError(f"{target}: entities stage requires a gazetteer profile")

        missing_labels = [name for name in analysis if name in LABEL_ANALYSES]
        if missing_labels and labels is None:
            raise ProfileError(
                f"{target}: label analysis requires a labels profile: "
                f"{', '.join(missing_labels)}"
            )
        missing_entities = [name for name in analysis if name in ENTITY_ANALYSES]
        if missing_entities and gazetteer is None:
            raise ProfileError(
                f"{target}: entity analysis requires a gazetteer profile: "
                f"{', '.join(missing_entities)}"
            )

        raw_city_id = data.get("city_id")
        try:
            city_id = int(raw_city_id) if raw_city_id not in (None, "") else None
        except (TypeError, ValueError) as exc:
            raise ProfileError(f"{target}: city_id must be an integer") from exc

        runtime = data.get("runtime") or {}
        if not isinstance(runtime, dict):
            raise ProfileError(f"{target}: runtime must be a mapping")

        return cls(
            name=name,
            root=root,
            timezone=timezone_name,
            languages=_strings(data.get("languages") or ["ru"]),
            queries=_strings(data.get("queries")),
            groups=_strings(data.get("groups")),
            city=str(data["city"]) if data.get("city") else None,
            city_id=city_id,
            input_csv=_resolve(root, data.get("input_csv"), "data/processed/vk_comments.csv"),
            output_dir=_resolve(root, data.get("output_dir"), "data/output"),
            raw_dir=_resolve(root, data.get("raw_dir"), "data/raw"),
            reports_dir=_resolve(root, data.get("reports_dir"), "reports"),
            relevance=relevance,
            labels=labels,
            gazetteer=gazetteer,
            sentiment=sentiment,
            enrichment=enrichment,
            analysis=analysis,
            runtime=runtime,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "root": str(self.root),
            "timezone": self.timezone,
            "languages": list(self.languages),
            "queries": list(self.queries),
            "groups": list(self.groups),
            "city": self.city,
            "city_id": self.city_id,
            "input_csv": str(self.input_csv),
            "output_dir": str(self.output_dir),
            "raw_dir": str(self.raw_dir),
            "reports_dir": str(self.reports_dir),
            "labels": self.labels.name if self.labels else None,
            "gazetteer_entries": len(self.gazetteer.entries) if self.gazetteer else 0,
            "enrichment": list(self.enrichment),
            "analysis": list(self.analysis),
            "runtime": dict(self.runtime),
        }
