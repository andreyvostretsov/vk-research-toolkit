"""Конфигурация рыночной ветки: `rent.yaml`.

Ветка не зависит от `project.yaml` дискурсивного конвейера, поэтому здесь свой
загрузчик и своя валидация. Пути в конфиге разрешаются относительно каталога
самого файла: конфиг проекта лежит в `projects/<name>/rent.yaml`, а данные — в
`projects/<name>/data/rent/`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml


class ConfigError(ValueError):
    """Ошибка конфигурации рыночной ветки."""


@dataclass(frozen=True)
class Period:
    start: date
    end: date


@dataclass(frozen=True)
class RentConfig:
    name: str
    timezone: str
    period: Period
    groups: tuple[str, ...]
    optional_groups: tuple[str, ...]
    raw_dir: Path
    out_dir: Path
    streets_csv: Path
    microdistricts_csv: Path
    monthly_price_min: int
    monthly_price_max: int
    area_min: float
    area_max: float
    min_ads_per_month: int
    root: Path


GROUP_KEYS = ("groups", "optional_groups")
PATH_KEYS = ("raw", "out", "streets", "microdistricts")
VALIDATION_DEFAULTS: dict[str, float] = {
    "monthly_price_min": 3000,
    "monthly_price_max": 500000,
    "area_min": 8,
    "area_max": 300,
    "min_ads_per_month": 30,
}


def _section(data: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = data.get(key)
    if not isinstance(value, Mapping):
        raise ConfigError(f"В rent.yaml отсутствует раздел `{key}`.")
    return value


def _as_date(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ConfigError(
            f"Поле `{field}` в rent.yaml должно быть датой вида ГГГГ-ММ-ДД, получено {value!r}."
        ) from exc


def _as_number(value: Any, field: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Поле `{field}` в rent.yaml должно быть числом, получено {value!r}.") from exc


def _as_group_tuple(value: Any, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        raise ConfigError(f"Поле `{field}` в rent.yaml должно быть списком, а не строкой.")
    if not isinstance(value, (list, tuple)):
        raise ConfigError(f"Поле `{field}` в rent.yaml должно быть списком.")
    groups = tuple(str(item).strip() for item in value if str(item).strip())
    return groups


def _resolve(root: Path, value: Any, field: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Путь `paths.{field}` в rent.yaml пустой или не строка.")
    path = Path(value)
    return path if path.is_absolute() else (root / path).resolve()


def load_rent_config(path: Path | str) -> RentConfig:
    """Прочитать и проверить `rent.yaml`."""
    config_path = Path(path)
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise ConfigError(f"Файл {config_path} не содержит YAML-словаря.")
    root = config_path.parent.resolve()

    timezone_name = str(data.get("timezone") or "").strip()
    if not timezone_name:
        raise ConfigError("В rent.yaml не задан `timezone`.")
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ConfigError(f"Неизвестный `timezone` в rent.yaml: {timezone_name!r}.") from exc

    groups = _as_group_tuple(data.get("groups"), "groups")
    if not groups:
        raise ConfigError("В rent.yaml список `groups` пуст: нужна хотя бы одна группа.")
    optional_groups = _as_group_tuple(data.get("optional_groups"), "optional_groups")

    period_raw = data.get("period")
    if not isinstance(period_raw, Mapping) or "start" not in period_raw or "end" not in period_raw:
        raise ConfigError("В rent.yaml раздел `period` должен содержать `start` и `end`.")
    period = Period(
        start=_as_date(period_raw["start"], "period.start"),
        end=_as_date(period_raw["end"], "period.end"),
    )
    if period.start > period.end:
        raise ConfigError(
            "В rent.yaml `period.start` позже `period.end`: "
            f"{period.start.isoformat()} > {period.end.isoformat()}."
        )

    validation_raw = data.get("validation")
    if validation_raw is None:
        validation_raw = {}
    if not isinstance(validation_raw, Mapping):
        raise ConfigError("В rent.yaml раздел `validation` должен быть словарём.")
    validation: dict[str, float] = {}
    for key, fallback in VALIDATION_DEFAULTS.items():
        validation[key] = _as_number(validation_raw.get(key, fallback), f"validation.{key}")
    if validation["monthly_price_min"] >= validation["monthly_price_max"]:
        raise ConfigError(
            "В rent.yaml `validation.monthly_price_min` должен быть меньше "
            "`validation.monthly_price_max`."
        )
    if validation["area_min"] >= validation["area_max"]:
        raise ConfigError(
            "В rent.yaml `validation.area_min` должен быть меньше `validation.area_max`."
        )

    paths_raw = _section(data, "paths")
    raw_dir = _resolve(root, paths_raw.get("raw", "data/rent/raw"), "raw")
    out_dir = _resolve(root, paths_raw.get("out", "data/rent/out"), "out")
    streets_csv = _resolve(root, paths_raw.get("streets", "data/rent/streets.csv"), "streets")
    microdistricts_csv = _resolve(
        root, paths_raw.get("microdistricts", "data/rent/microdistricts.csv"), "microdistricts"
    )
    for field, file_path in (("streets", streets_csv), ("microdistricts", microdistricts_csv)):
        if not file_path.is_file():
            raise ConfigError(
                f"В rent.yaml `paths.{field}` указывает на отсутствующий файл: {file_path}."
            )

    return RentConfig(
        name=str(data.get("name") or "rent").strip(),
        timezone=timezone_name,
        period=period,
        groups=groups,
        optional_groups=optional_groups,
        raw_dir=raw_dir,
        out_dir=out_dir,
        streets_csv=streets_csv,
        microdistricts_csv=microdistricts_csv,
        monthly_price_min=int(validation["monthly_price_min"]),
        monthly_price_max=int(validation["monthly_price_max"]),
        area_min=float(validation["area_min"]),
        area_max=float(validation["area_max"]),
        min_ads_per_month=int(validation["min_ads_per_month"]),
        root=root,
    )


def repo_root(start: Path | None = None) -> Path:
    """Найти корень проекта: ближайший каталог вверх, где есть `src/rent`."""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "src" / "rent" / "__init__.py").is_file():
            return candidate
    raise ConfigError(f"Не удалось найти корень проекта выше {current}: нет src/rent/__init__.py.")
