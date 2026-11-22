from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from src.discovery import run_discovery
from src.profiles import ProfileError
from src.project import ProjectProfile


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search public VK communities by keywords and rank them for research."
    )
    parser.add_argument(
        "--project",
        default="projects/migration_georgia",
        help="Project directory containing project.yaml.",
    )
    parser.add_argument("--query", action="append", default=[], help="Search query; repeatable.")
    parser.add_argument("--queries-file", default=None, help="Text file with one query per line.")
    parser.add_argument("--city", default=None, help="Override the project city filter.")
    parser.add_argument("--city-id", type=int, default=None, help="Override the VK city id.")
    parser.add_argument("--count", type=int, default=30, help="Recent posts per group.")
    parser.add_argument("--min-members", type=int, default=0, help="Skip smaller groups.")
    parser.add_argument(
        "--min-relevance",
        type=int,
        default=None,
        help="Drop candidates below this relevance score; defaults to the profile.",
    )
    parser.add_argument(
        "--max-candidates",
        type=int,
        default=45,
        help="How many candidates to check through the VK API; 0 means all.",
    )
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between catalog requests.")
    parser.add_argument("--output", default=None, help="Where to write the ranked table.")
    parser.add_argument("--no-api", action="store_true", help="Only harvest catalog candidates.")
    parser.add_argument("--token", default=None, help="VK token; defaults to VK_TOKEN.")
    return parser.parse_args()


def read_queries(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def main() -> int:
    load_dotenv()
    args = parse_args()

    project = Path(args.project)
    config_path = project / "project.yaml" if project.is_dir() else project
    try:
        profile = ProjectProfile.from_yaml(config_path)
    except ProfileError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.city is not None or args.city_id is not None:
        profile = replace(
            profile,
            city=args.city if args.city is not None else profile.city,
            city_id=args.city_id if args.city_id is not None else profile.city_id,
        )

    queries = list(args.query)
    if not queries and args.queries_file:
        queries = read_queries(Path(args.queries_file))

    token = args.token or os.getenv("VK_TOKEN", "")
    if not token and not args.no_api:
        print("VK_TOKEN is not set. Put it into .env or pass --token.", file=sys.stderr)
        return 2

    output = Path(args.output) if args.output else profile.reports_dir / "group_search_results.csv"
    try:
        rows = run_discovery(
            profile,
            queries=queries,
            count=args.count,
            min_members=args.min_members,
            min_relevance=args.min_relevance,
            max_candidates=args.max_candidates,
            delay=args.delay,
            output=output,
            no_api=args.no_api,
            token=token or None,
        )
    except ProfileError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    for row in rows[:20]:
        metrics = row.activity
        activity = (
            f"activity={metrics.score} posts={metrics.posts} comments={metrics.total_comments} "
            f"avg={metrics.avg_comments} last={metrics.latest_post or 'n/a'}"
            if metrics
            else "activity=n/a"
        )
        print(
            f"[{row.verdict}] final={row.final} relevance={row.relevance.score} "
            f"{row.candidate.screen_name} | {row.candidate.name} | {activity}"
        )
        print(f"  {row.relevance.reasons}")

    counts = {
        label: sum(1 for row in rows if row.verdict == label)
        for label in ("recommended", "borderline", "candidate", "reject")
    }
    print(
        f"\nrecommended={counts['recommended']} borderline={counts['borderline']} "
        f"candidates={counts['candidate']} rejected={counts['reject']}"
    )
    print(f"CSV: {output}")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
