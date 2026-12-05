"""Push one event into the backend (card B1.9a, contract 11.2): python tools/inject.py zone.enter --zone desk"""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys
import time
from pathlib import Path

import httpx

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def default_source(type_: str, host: str | None) -> str:
    prefix = type_.split(".")[0]
    if prefix in ("zone", "door", "sensing"):
        return "sensing"
    if prefix in ("badge", "radio"):
        return prefix
    if type_ in ("auth.attempt", "auth.login", "auth.api_call"):
        return "portal"
    if prefix in ("auth", "net", "usb"):
        return f"agent:{host}" if host else "portal"
    return "operator"


def parse_data(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        try:
            data = ast.literal_eval(text)  # single-quoted JSON from Linux shells
        except (ValueError, SyntaxError):
            raise ValueError(f"--data is not valid JSON: {text}") from None
    if not isinstance(data, dict):
        raise ValueError("--data must be a JSON object")
    return data


def build_event(args: argparse.Namespace) -> dict:
    title = args.type + (f" {args.zone}" if args.zone else "") + (f" {args.host}" if args.host else "")
    event = {
        "type": args.type,
        "severity": args.severity,
        "source": args.source or default_source(args.type, args.host),
        "title": args.title or title,
        "zone": args.zone,
        "host": args.host,
        "data": parse_data(args.data),
        "related": [r.strip() for r in args.related.split(",") if r.strip()] if args.related else [],
    }
    if args.layer:  # backend infers it from the type otherwise
        event["layer"] = args.layer
    return event


def get_token() -> str | None:
    if os.environ.get("BVL_TOKEN"):
        return os.environ["BVL_TOKEN"]
    if ENV_PATH.is_file():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("BVL_TOKEN="):
                return line.split("=", 1)[1].strip().strip("\"'") or None
    return None


SCENARIO_NAMES = ["normal", "tailgate", "empty_room", "ghost_usb", "blind", "exfil", "radio"]  # keep in sync with sim.py


def run_scenario(args: argparse.Namespace) -> int:
    token = get_token()
    if not token:
        print("BVL_TOKEN not found: set it or create .env")
        return 2
    try:
        r = httpx.post(f"{args.url}/api/sim/scenario", json={"name": args.scenario},
                       headers={"Authorization": f"Bearer {token}"}, timeout=10)
    except httpx.HTTPError as e:
        print(f"cannot reach {args.url}: {e}")
        return 1
    if r.is_error:
        print(r.status_code, r.text)
        return 1
    duration = r.json()["duration_s"]
    print(f"started {args.scenario} ({duration}s)")
    if args.wait:
        time.sleep(duration + 1.0)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Inject one event into the backend.")
    p.add_argument("type", nargs="?")
    p.add_argument("--zone")
    p.add_argument("--host")
    p.add_argument("--data", default="{}")
    p.add_argument("--severity", default="info")
    p.add_argument("--title")
    p.add_argument("--source")
    p.add_argument("--layer")
    p.add_argument("--related")
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--scenario")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--list-scenarios", action="store_true")
    args = p.parse_args(argv)

    if args.list_scenarios:
        print(*SCENARIO_NAMES, sep="\n")
        return 0
    if args.scenario:
        return run_scenario(args)
    if not args.type:
        p.error("the following arguments are required: type")
    try:
        event = build_event(args)
    except ValueError as e:
        print(e)
        return 2
    if args.dry_run:
        print(json.dumps(event, indent=2))
        return 0

    token = get_token()
    if not token:
        print("BVL_TOKEN not found: set it or create .env")
        return 2
    try:
        r = httpx.post(f"{args.url}/api/events", json=event, headers={"Authorization": f"Bearer {token}"}, timeout=10)
    except httpx.HTTPError as e:
        print(f"cannot reach {args.url}: {e}")
        return 1
    if r.is_error:
        print(r.status_code, r.text)
        return 1
    print(r.json()["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
