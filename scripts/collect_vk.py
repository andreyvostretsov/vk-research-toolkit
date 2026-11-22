from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from src.vk_collector import VKClient, collect_group, parse_group_ref, write_outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Deprecated: use 'python vk_research.py collect --project DIR' instead."
    )
    parser.add_argument(
        "--group",
        action="append",
        required=True,
        help="VK group URL, @screen_name, or numeric id. Repeat for several groups.",
    )
    parser.add_argument("--months", type=int, default=6, help="How many months back to collect.")
    parser.add_argument("--max-posts", type=int, default=300, help="Max posts per group.")
    parser.add_argument("--output-dir", default="data/processed", help="Where CSV outputs go.")
    parser.add_argument("--raw-dir", default="data/raw/vk", help="Where raw JSON goes.")
    parser.add_argument("--delay", type=float, default=0.34, help="Delay between API calls, seconds.")
    parser.add_argument("--token", default=None, help="VK access token; defaults to VK_TOKEN.")
    return parser.parse_args()


def main() -> int:
    load_dotenv()
    args = parse_args()
    token = args.token or os.getenv("VK_TOKEN", "")
    if not token:
        print("VK_TOKEN is not set. Put it into .env or pass --token.", file=sys.stderr)
        return 2

    client = VKClient(
        token=token,
        api_version=os.getenv("VK_API_VERSION", "5.199"),
        delay=args.delay,
    )
    records = []
    logs = []
    for raw_ref in args.group:
        try:
            ref = parse_group_ref(raw_ref)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print(f"Collecting {ref} ...")
        group_records, log = collect_group(
            client=client,
            group_ref=ref,
            months=args.months,
            max_posts=args.max_posts,
            raw_dir=Path(args.raw_dir),
        )
        records.extend(group_records)
        logs.append(log)
        print(f"  posts={log['posts_seen']} comments={log['comments_seen']}")

    paths = write_outputs(records, logs, Path(args.output_dir), Path(args.raw_dir))
    print(f"Full table: {paths['full']}")
    print(f"Pipeline table: {paths['pipeline']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
