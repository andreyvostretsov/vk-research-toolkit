from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from src.group_ranking import GroupMetrics, evaluate_group, sort_metrics
from src.vk_collector import VKClient, parse_group_ref


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect several VK communities and rank them by comment activity."
    )
    parser.add_argument(
        "--group",
        action="append",
        default=[],
        help="VK URL, @screen_name, or numeric id. Repeat for several groups.",
    )
    parser.add_argument(
        "--groups-file",
        default="configs/group_candidates.txt",
        help="Text file with one group reference per line.",
    )
    parser.add_argument("--count", type=int, default=30, help="How many recent posts to inspect.")
    parser.add_argument("--min-members", type=int, default=0, help="Skip smaller communities.")
    parser.add_argument(
        "--output",
        default="reports/group_candidates.csv",
        help="Where to write the ranking table.",
    )
    parser.add_argument("--token", default=None, help="VK token; defaults to VK_TOKEN.")
    return parser.parse_args()


def read_refs(path: Path) -> list[str]:
    if not path.exists():
        return []
    refs: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        refs.append(value)
    return refs


def inspect_group(client: VKClient, ref: str, count: int) -> GroupMetrics:
    payload = client.call(
        "groups.getById",
        group_id=ref,
        fields="members_count,is_closed,type,description,screen_name,status",
    )
    groups = payload.get("groups", []) if isinstance(payload, dict) else payload
    if not groups:
        raise RuntimeError(f"group not found: {ref}")
    info = groups[0]
    response = client.call(
        "wall.get",
        owner_id=-int(info["id"]),
        count=min(max(count, 1), 100),
        filter="all",
    )
    posts = response.get("items", []) if isinstance(response, dict) else []
    return evaluate_group(ref=ref, info=info, posts=posts)


def write_csv(rows: list[GroupMetrics], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(GroupMetrics.__dataclass_fields__)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row.to_row())


def main() -> int:
    load_dotenv()
    args = parse_args()
    token = args.token or os.getenv("VK_TOKEN", "")
    if not token:
        print("VK_TOKEN is not set. Put it into .env or pass --token.", file=sys.stderr)
        return 2

    refs = list(args.group)
    if not refs:
        refs = read_refs(Path(args.groups_file))
    if not refs:
        print(
            f"No groups. Add one URL per line to {args.groups_file} "
            "or pass --group https://vk.com/COMMUNITY.",
            file=sys.stderr,
        )
        return 2

    client = VKClient(token=token, api_version=os.getenv("VK_API_VERSION", "5.199"))
    rows: list[GroupMetrics] = []
    errors: list[tuple[str, str]] = []
    seen: set[str] = set()

    for raw_ref in refs:
        try:
            ref = parse_group_ref(raw_ref)
        except ValueError as exc:
            errors.append((raw_ref, str(exc)))
            continue
        if ref in seen:
            continue
        seen.add(ref)
        try:
            row = inspect_group(client, ref, args.count)
        except RuntimeError as exc:
            errors.append((ref, str(exc)))
            continue
        if args.min_members and row.members_count < args.min_members:
            print(f"[skip] {row.name}: {row.members_count} members < {args.min_members}")
            continue
        rows.append(row)

    rows = sort_metrics(rows)
    for row in rows:
        print(
            f"[{row.verdict}] score={row.score} {row.screen_name} | {row.name}\n"
            f"  members={row.members_count} posts={row.posts} "
            f"with_comments={row.posts_with_comments} comments={row.total_comments} "
            f"avg={row.avg_comments} share={row.comment_share:.0%} "
            f"last={row.latest_post or 'n/a'}\n"
            f"  reasons: {row.reasons}"
        )

    if rows:
        write_csv(rows, Path(args.output))
        print(f"\nCSV: {args.output}")

    if errors:
        print("\n=== errors ===", file=sys.stderr)
        for ref, message in errors:
            print(f"{ref}: {message}", file=sys.stderr)

    counts = {label: sum(1 for row in rows if row.verdict == label) for label in ("recommended", "borderline", "reject")}
    print(
        f"\nrecommended={counts['recommended']} borderline={counts['borderline']} "
        f"rejected={counts['reject']} errors={len(errors)}"
    )
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
