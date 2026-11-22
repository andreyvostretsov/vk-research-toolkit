from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from src.vk_collector import VKClient, parse_group_ref

TBILISI = ZoneInfo("Asia/Tbilisi")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect a VK group before collecting.")
    parser.add_argument("--group", required=True, help="VK URL, @screen_name, or numeric id.")
    parser.add_argument("--count", type=int, default=10, help="How many recent posts to show.")
    parser.add_argument("--token", default=None, help="VK token; defaults to VK_TOKEN.")
    return parser.parse_args()


def main() -> int:
    load_dotenv()
    args = parse_args()
    token = args.token or os.getenv("VK_TOKEN", "")
    if not token:
        print("VK_TOKEN is not set", file=sys.stderr)
        return 2

    ref = parse_group_ref(args.group)
    client = VKClient(token=token, api_version=os.getenv("VK_API_VERSION", "5.199"))
    payload = client.call(
        "groups.getById",
        group_id=ref,
        fields="description,members_count,is_closed,type,status,screen_name",
    )
    groups = payload.get("groups", []) if isinstance(payload, dict) else payload
    if not groups:
        print(f"Group not found: {ref}")
        return 1
    group = groups[0]
    print("=== group ===")
    for key in ("id", "name", "screen_name", "members_count", "is_closed", "type", "status"):
        print(f"{key}: {group.get(key)}")
    description = str(group.get("description", ""))[:300]
    print(f"description: {description}")

    response = client.call("wall.get", owner_id=-int(group["id"]), count=min(args.count, 100), filter="all")
    items = response.get("items", []) if isinstance(response, dict) else []
    print("\n=== wall ===")
    print(f"wall count: {response.get('count') if isinstance(response, dict) else 'n/a'}")
    print(f"items returned: {len(items)}")
    with_comments = sum(1 for post in items if int((post.get("comments") or {}).get("count", 0) or 0) > 0)
    total_comments = sum(int((post.get("comments") or {}).get("count", 0) or 0) for post in items)
    if items:
        print(
            f"posts with comments: {with_comments}/{len(items)}; "
            f"total comments: {total_comments}; "
            f"avg comments/post: {total_comments / len(items):.2f}"
        )
    for post in items:
        date = datetime.fromtimestamp(int(post.get("date", 0)), tz=timezone.utc).astimezone(TBILISI)
        comments = int((post.get("comments") or {}).get("count", 0) or 0)
        text = " ".join(str(post.get("text", "")).split())[:120]
        print(f"{date:%d.%m.%Y %H:%M} | post={post.get('id')} | comments={comments} | {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
