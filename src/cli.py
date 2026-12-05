from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

from dotenv import load_dotenv

from .discovery import run_discovery
from .pipeline import run_pipeline
from .profiles import ProfileError
from .project import ProjectProfile
from .vk_collector import VKClient, collect_group, parse_group_ref, write_outputs


def _add_project(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project", required=True, help="Project directory with project.yaml.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect and analyze public VK data for a research project."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    discover = subparsers.add_parser("discover", help="Search and rank VK communities.")
    _add_project(discover)
    discover.add_argument("--query", action="append", default=[], help="Query; repeatable.")
    discover.add_argument("--count", type=int, default=30, help="Recent posts per group.")
    discover.add_argument("--min-members", type=int, default=0)
    discover.add_argument("--min-relevance", type=int, default=None)
    discover.add_argument("--max-candidates", type=int, default=45)
    discover.add_argument("--delay", type=float, default=1.0)
    discover.add_argument("--output", default=None)
    discover.add_argument("--no-api", action="store_true")
    discover.add_argument("--token", default=None)

    collect = subparsers.add_parser("collect", help="Collect posts and comments.")
    _add_project(collect)
    collect.add_argument("--group", action="append", default=[], help="VK group; repeatable.")
    collect.add_argument("--months", type=int, default=6)
    collect.add_argument("--max-posts", type=int, default=300)
    collect.add_argument("--delay", type=float, default=0.34)
    collect.add_argument("--token", default=None)

    analyze = subparsers.add_parser("analyze", help="Run the analysis pipeline.")
    _add_project(analyze)
    analyze.add_argument("--input", default=None, help="Optional CSV override.")

    from .rent.cli import add_rent_parser

    add_rent_parser(subparsers)
    return parser


def _load_profile(path: str) -> ProjectProfile:
    project = Path(path)
    config_path = project / "project.yaml" if project.is_dir() else project
    return ProjectProfile.from_yaml(config_path)


def _analyze(profile: ProjectProfile, args: argparse.Namespace) -> int:
    if args.input:
        profile = replace(profile, input_csv=Path(args.input))
    run_pipeline(profile)
    return 0


def _discover(profile: ProjectProfile, args: argparse.Namespace) -> int:
    token = args.token or os.getenv("VK_TOKEN", "")
    if not token and not args.no_api:
        print("VK_TOKEN is not set. Put it into .env or pass --token.", file=sys.stderr)
        return 2
    output = Path(args.output) if args.output else profile.reports_dir / "group_search_results.csv"
    rows = run_discovery(
        profile,
        queries=args.query,
        count=args.count,
        min_members=args.min_members,
        min_relevance=args.min_relevance,
        max_candidates=args.max_candidates,
        delay=args.delay,
        output=output,
        no_api=args.no_api,
        token=token or None,
    )
    for row in rows[:20]:
        print(
            f"[{row.verdict}] final={row.final} relevance={row.relevance.score} "
            f"{row.candidate.screen_name} | {row.candidate.name}"
        )
    print(f"CSV: {output}")
    return 0 if rows else 1


def _collect(profile: ProjectProfile, args: argparse.Namespace) -> int:
    token = args.token or os.getenv("VK_TOKEN", "")
    if not token:
        print("VK_TOKEN is not set. Put it into .env or pass --token.", file=sys.stderr)
        return 2
    refs = list(args.group) or list(profile.groups)
    if not refs:
        print("No groups: pass --group or fill groups in project.yaml.", file=sys.stderr)
        return 2

    client = VKClient(
        token=token,
        api_version=os.getenv("VK_API_VERSION", "5.199"),
        delay=args.delay,
        timezone_name=profile.timezone,
    )
    records = []
    logs = []
    for raw_ref in refs:
        try:
            ref = parse_group_ref(raw_ref)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            continue
        print(f"Collecting {ref} ...")
        try:
            group_records, log = collect_group(
                client=client,
                group_ref=ref,
                months=args.months,
                max_posts=args.max_posts,
                raw_dir=profile.raw_dir,
            )
        except RuntimeError as exc:
            print(f"{ref}: {exc}", file=sys.stderr)
            continue
        records.extend(group_records)
        logs.append(log)
        print(f"  posts={log['posts_seen']} comments={log['comments_seen']}")

    if not records:
        print("No data collected; existing files left untouched.", file=sys.stderr)
        return 1
    paths = write_outputs(records, logs, profile.input_csv.parent, profile.raw_dir)
    print(f"Full table: {paths['full']}")
    print(f"Pipeline table: {paths['pipeline']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)
    if getattr(args, "command", None) == "rent":
        from .rent.cli import rent_main

        return rent_main(args)
    try:
        profile = _load_profile(args.project)
        if args.command == "analyze":
            return _analyze(profile, args)
        if args.command == "discover":
            return _discover(profile, args)
        if args.command == "collect":
            return _collect(profile, args)
    except (ProfileError, FileNotFoundError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
