"""Подкоманды рыночной ветки: `collect`, `build`, `report`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from .aggregate import quality_report
from .clean import build_ads
from .collect import collect_posts, read_posts
from .config import ConfigError, RentConfig, load_rent_config
from .geo import GeoResolver
from .report import (
    unknown_streets_table,
    write_motive_artifacts,
    write_plots,
    write_readme,
    write_tables,
)

ADS_FILE = "ads.csv"


def add_rent_parser(subparsers: Any) -> None:
    """Зарегистрировать `rent` с вложенными командами."""
    rent = subparsers.add_parser(
        "rent", help="Rent market branch: collect posts, build ads, write report."
    )
    rent_sub = rent.add_subparsers(dest="rent_command", required=True)

    collect = rent_sub.add_parser("collect", help="Collect wall posts into data/rent/raw.")
    collect.add_argument("--config", required=True, help="Path to rent.yaml.")
    collect.add_argument("--refresh", action="store_true", help="Re-download from scratch.")
    collect.add_argument("--token", default=None, help="VK token; defaults to VK_TOKEN.")
    collect.add_argument("--delay", type=float, default=0.34, help="Pause between requests.")

    build = rent_sub.add_parser("build", help="JSONL posts -> ads.csv.")
    build.add_argument("--config", required=True, help="Path to rent.yaml.")

    report = rent_sub.add_parser("report", help="ads.csv -> tables, plots, quality.json.")
    report.add_argument("--config", required=True, help="Path to rent.yaml.")

    motives = rent_sub.add_parser("motives", help="ads_clean.csv -> motive tables and heat map.")
    motives.add_argument(
        "--config",
        default="projects/krasnoyarsk_rent/rent.yaml",
        help="Path to rent.yaml; defaults to the Krasnoyarsk project.",
    )


def _collect(config: RentConfig, args: argparse.Namespace) -> int:
    from ..vk_collector import VKClient

    token = args.token or os.getenv("VK_TOKEN", "")
    if not token:
        print("VK_TOKEN не задан. Положите его в .env или передайте --token.", file=sys.stderr)
        return 2

    client = VKClient(
        token=token,
        api_version=os.getenv("VK_API_VERSION", "5.199"),
        delay=args.delay,
        timezone_name=config.timezone,
    )
    print(f"Сбор в {config.raw_dir} ...")
    try:
        results = collect_posts(config, client, refresh=args.refresh)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for result in results:
        print(
            f"{result.group}: постов={result.posts} "
            f"с {result.oldest} по {result.newest}"
        )
    return 0 if results else 1


def _build(config: RentConfig) -> int:
    if not config.raw_dir.is_dir():
        print(f"Нет каталога с постами: {config.raw_dir}. Сначала запустите rent collect.", file=sys.stderr)
        return 2
    posts = read_posts(config.raw_dir)
    if not posts:
        print(f"В {config.raw_dir} нет собранных постов. Сначала запустите rent collect.", file=sys.stderr)
        return 2

    resolver = GeoResolver.from_csv(config.streets_csv, config.microdistricts_csv)
    stats: dict[str, int] = {}
    ads = build_ads(posts, resolver, config, stats=stats)
    config.out_dir.mkdir(parents=True, exist_ok=True)
    target = config.out_dir / ADS_FILE
    ads.to_csv(target, index=False, encoding="utf-8")
    (config.out_dir / "build_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Постов: {len(posts)}; объявлений в таблице: {len(ads)}")
    print(f"Отброшено: {stats}")
    print(f"Таблица: {target}")
    return 0


def _report(config: RentConfig) -> int:
    target = config.out_dir / ADS_FILE
    if not target.is_file():
        print(f"Нет таблицы объявлений: {target}. Сначала запустите rent build.", file=sys.stderr)
        return 2

    ads = pd.read_csv(target, low_memory=False)
    posts_total = sum(
        1
        for path in config.raw_dir.glob("*.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    unknown = unknown_streets_table(ads)
    stats_path = config.out_dir / "build_stats.json"
    build_stats = (
        json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.is_file() else {}
    )
    quality = quality_report(
        ads,
        posts_total=posts_total,
        unknown_streets=list(unknown["street"]),
        geo_conflicts=int(build_stats.get("geo_conflicts", 0)),
    )
    audit_path = config.out_dir / "audit_errors.json"
    if audit_path.is_file():
        quality["audit_errors"] = json.loads(audit_path.read_text(encoding="utf-8"))
    if build_stats:
        quality["dropped_by_flag"] = build_stats
    paths = write_tables(
        ads,
        config.out_dir,
        quality,
        optional_groups=config.optional_groups,
        min_ads_per_month=config.min_ads_per_month,
    )
    write_plots(ads, config.out_dir)
    write_readme(config.out_dir, quality, config)
    if _motives(config) != 0:
        return 2

    for name, path in paths.items():
        print(f"{name}: {path}")
    print(f"Таблицы и графики: {config.out_dir}")
    return 0


def _motives(config: RentConfig) -> int:
    """Мотивы по районам: читает основную выборку, пишет таблицы, карту и сводку."""
    path = config.out_dir / "ads_clean.csv"
    if not path.is_file():
        print(f"Нет таблицы {path}. Сначала запустите rent build и rent report.", file=sys.stderr)
        return 2
    ads = pd.read_csv(path, low_memory=False)
    paths = write_motive_artifacts(ads, config.out_dir)
    quality = json.loads(paths["quality"].read_text(encoding="utf-8"))
    print(
        f"Свободных текстов: {quality['free_texts']} из {quality['ads']}; "
        f"кодов: {quality['codes']}; шаблонных: {quality['template_share']:.1%}"
    )
    if quality["thin_districts"]:
        print(f"Мало объявлений: {', '.join(quality['thin_districts'])}")
    for name, target in paths.items():
        print(f"{name}: {target}")
    return 0


def rent_main(args: argparse.Namespace) -> int:
    """Точка входа рыночной ветки; вызывается до загрузки `ProjectProfile`."""
    try:
        config = load_rent_config(Path(args.config))
        command = getattr(args, "rent_command", None)
        if command == "collect":
            return _collect(config, args)
        if command == "build":
            return _build(config)
        if command == "report":
            return _report(config)
        if command == "motives":
            return _motives(config)
        print(f"Неизвестная команда rent: {command}", file=sys.stderr)
        return 2
    except (ConfigError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
