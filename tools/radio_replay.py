"""Replay a recorded (or synthetic) radio deauth flood through the real pipeline (card D4.4).

Lines go to ``POST /api/ingest/lines`` with ``origin: "replay"`` so the dashboard
shows REPLAY. This tool only makes HTTP requests: nothing is transmitted over the air.

Usage (repo root):
    python tools/radio_replay.py --file recordings/radio-deauth.jsonl [--speed 1.0]
                                 [--url http://127.0.0.1:8000] [--batch 10] [--dry-run]
    python tools/radio_replay.py --synthetic [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_BATCH_SPAN_S = 0.5
_PREFIXES = ("MGMT,", "MGMTSUM,", "LOG,")


def _get_env_value(key: str) -> str | None:
    value = os.environ.get(key)
    if value:
        return value
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k.strip() == key:
                v = v.strip().strip("'\"")
                if v:
                    return v
    return None


def load_recording(path: str) -> list[tuple[float, str]]:
    items: list[tuple[float, str]] = []
    with Path(path).open(encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                t = float(obj["t"])
                line = str(obj["line"])
            except (ValueError, KeyError, TypeError):
                continue
            if line.startswith(_PREFIXES):
                items.append((t, line))
    items.sort(key=lambda it: it[0])
    return items


def synthetic_lines(node: int = 1, count: int = 60, rate_hz: int = 20) -> list[tuple[float, str]]:
    items: list[tuple[float, str]] = [(0.0, f"LOG,{node},I,synthetic radio replay (not a real attack)")]
    for i in range(count):
        ts_us = 1_000_000 + i * 50_000
        items.append((
            i / rate_hz,
            f"MGMT,{node},{ts_us},DEAUTH,-50,ff:ff:ff:ff:ff:ff,02:00:00:00:00:02,02:00:00:00:00:02,7",
        ))
    ts_us = 1_000_000 + count * 50_000
    items.append((count / rate_hz + 0.1, f"MGMTSUM,{node},{ts_us},{count},0,0"))
    return items


def post_lines(url, token, lines, post=None) -> int:
    if post is None:
        import httpx

        post = httpx.post
    resp = post(
        f"{url}/api/ingest/lines",
        headers={"Authorization": f"Bearer {token}"},
        json={"lines": lines, "origin": "replay"},
        timeout=5.0,
    )
    return resp.json()["accepted"]


def run(items, url, token, speed, batch, post=None, sleep=time.sleep, dry_run=False) -> int:
    if not items:
        return 0
    batch = max(1, int(batch))
    speed = speed if speed > 0 else 1.0
    t0 = items[0][0]
    prev = 0.0
    accepted = 0
    chunks: list[list[tuple[float, str]]] = []
    for it in items:
        if chunks and len(chunks[-1]) < batch and it[0] - chunks[-1][0][0] <= MAX_BATCH_SPAN_S:
            chunks[-1].append(it)
        else:
            chunks.append([it])
    for chunk in chunks:
        at = (chunk[0][0] - t0) / speed
        wait = at - prev
        if wait > 0:
            sleep(wait)
        prev = max(prev, at)
        lines = [line for _, line in chunk]
        if dry_run:
            for line in lines:
                print(line)
            accepted += len(lines)
        else:
            accepted += post_lines(url, token, lines, post=post)
    return accepted


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Replay recorded or synthetic radio lines (HTTP only, never transmits)")
    ap.add_argument("--file")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if args.synthetic:
        items = synthetic_lines()
    elif args.file:
        try:
            items = load_recording(args.file)
        except OSError as exc:
            print(f"error: cannot read {args.file}: {exc}", file=sys.stderr)
            return 2
    else:
        print("error: give --file RECORDING or --synthetic", file=sys.stderr)
        return 2
    if not items:
        print("error: no usable radio lines (MGMT/MGMTSUM/LOG) found", file=sys.stderr)
        return 2

    url = args.url.rstrip("/")
    token = _get_env_value("BVL_TOKEN")
    if not token and not args.dry_run:
        print("error: BVL_TOKEN not set (env or .env)", file=sys.stderr)
        return 2

    print(f"REPLAY: sending {len(items)} recorded radio lines to {url} (origin=replay). "
          "Nothing is transmitted over the air.")
    if args.synthetic:
        print("SYNTHETIC replay: generated lines, not a real attack. Say so on stage.")
    try:
        total = run(items, url, token, args.speed, args.batch, dry_run=args.dry_run)
    except Exception as exc:  # network/HTTP errors: report, do not traceback on stage
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"done: {total} lines {'printed (dry run)' if args.dry_run else 'accepted'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
