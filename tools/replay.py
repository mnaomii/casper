"""Replay a raw recording into a running backend over HTTP (card A6.2).

Same data path as live: lines go to ``POST /api/ingest/lines`` with
``origin: "replay"``, so the dashboard shows the REPLAY badge (A6.4).

Usage (repo root):
    python tools/replay.py recordings/s1-normal-101500.jsonl [--speed 1.0] [--url http://127.0.0.1:8000]
                           [--batch-ms 200] [--token TOKEN] [--dry-run] [--install-calibration]

Token order: --token, env BVL_TOKEN, the BVL_TOKEN= line in .env. Replays are
judged against the backend's current calibration: use --install-calibration
(copies the recording's sidecar to data/calibration.json) and restart the
backend if the recording was made with a different calibration.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def load_recording(path) -> list[dict]:
    """Rows ``{"t", "port", "line"}`` sorted by ``t``; malformed lines skipped."""
    rows = []
    with Path(path).open(encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                rows.append({"t": float(obj["t"]), "port": obj.get("port", "replay"), "line": str(obj["line"])})
            except (ValueError, KeyError, TypeError):
                continue
    rows.sort(key=lambda r: r["t"])
    return rows


def make_batches(records: list[dict], speed: float, batch_ms: float) -> list[tuple[float, list[str]]]:
    """Group records into ``(delay_s_since_start, lines)``; one batch per ``batch_ms`` window."""
    if not records:
        return []
    window = batch_ms / 1000.0
    t0 = records[0]["t"]
    batches: list[tuple[float, list[str]]] = []
    batch_start = None
    for r in records:
        if batch_start is None or r["t"] - batch_start >= window - 1e-9:
            batch_start = r["t"]
            delay = (batch_start - t0) / speed if speed > 0 else 0.0
            batches.append((delay, []))
        batches[-1][1].append(r["line"])
    return batches


def post_batch(client: httpx.Client, url: str, token: str, lines: list[str]) -> httpx.Response:
    resp = client.post(url.rstrip("/") + "/api/ingest/lines",
                       json={"lines": lines, "origin": "replay"},
                       headers={"Authorization": f"Bearer {token}"})
    resp.raise_for_status()
    return resp


def resolve_token(arg: str | None, env: dict | None = None, env_file: Path | None = None) -> str | None:
    if arg:
        return arg
    env = os.environ if env is None else env
    if env.get("BVL_TOKEN"):
        return env["BVL_TOKEN"]
    env_file = ROOT / ".env" if env_file is None else env_file
    try:
        for line in Path(env_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("BVL_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    except OSError:
        pass
    return None


def install_calibration(recording: Path, target: Path | None = None) -> Path | None:
    side = recording.with_name(recording.name + ".calibration.json")
    if not side.is_file():
        return None
    target = ROOT / "data" / "calibration.json" if target is None else target
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(side, target)
    return target


def main(argv: list[str] | None = None, *, client: httpx.Client | None = None, sleep=time.sleep,
         clock=time.monotonic) -> int:
    ap = argparse.ArgumentParser(description="Replay a raw recording into a running backend")
    ap.add_argument("file")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--batch-ms", type=float, default=200.0)
    ap.add_argument("--token")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--install-calibration", action="store_true")
    args = ap.parse_args(argv)

    path = Path(args.file)
    if args.install_calibration:
        target = install_calibration(path)
        if target is None:
            print(f"no calibration sidecar next to {path}", file=sys.stderr)
            return 1
        print(f"installed {target}; restart the backend to load it")

    records = load_recording(path)
    batches = make_batches(records, args.speed, args.batch_ms)
    duration = batches[-1][0] if batches else 0.0
    n_lines = sum(len(b[1]) for b in batches)

    if args.dry_run:
        rate = n_lines / duration if duration > 0 else float(n_lines)
        print(f"{len(batches)} batches, {n_lines} lines, {duration:.1f} s, {rate:.0f} lines/s (dry run, nothing sent)")
        return 0

    token = resolve_token(args.token)
    if not token:
        print("no token: pass --token, set BVL_TOKEN or fill .env", file=sys.stderr)
        return 1

    own_client = client is None
    client = client or httpx.Client(timeout=10.0)
    try:
        start = clock()
        for delay, lines in batches:
            wait = start + delay - clock()
            if wait > 0:
                sleep(wait)
            try:
                post_batch(client, args.url, token, lines)
            except httpx.HTTPError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 1
    finally:
        if own_client:
            client.close()
    print(f"replayed {n_lines} lines in {len(batches)} batches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
