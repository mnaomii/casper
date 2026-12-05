"""Replay recordings through a live backend and compare the zone/door events to expected files (B6.11)."""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TYPES = ("zone.enter", "zone.exit", "door.cross")


def extract(events):
    """Ordered [{type, zone, direction}] of the events a sensing change could break; timestamps ignored."""
    return [{"type": e["type"], "zone": e.get("zone"), "direction": (e.get("data") or {}).get("direction")}
            for e in events if e["type"] in TYPES]


def compare(expected, actual):
    """Empty list when equal, else one message with counts and the first differing index."""
    if expected == actual:
        return []
    i = next((i for i, (x, y) in enumerate(zip(expected, actual)) if x != y), min(len(expected), len(actual)))
    return [f"expected {len(expected)} events got {len(actual)}, first difference at index {i}"]


def call(base, path, token):
    req = urllib.request.Request(base + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def run_one(rec, base, token):
    last = call(base, "/api/events?since=0&limit=1", token)
    start = last[-1]["ts"] if last else 0  # server clock: newest event so far
    subprocess.run([sys.executable, str(ROOT / "tools" / "replay.py"), str(rec), "--speed", "10",
                    "--url", base, "--token", token], check=True)
    time.sleep(1.5)  # let the pipeline drain
    return extract(call(base, f"/api/events?since={start}&limit=1000", token))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--dir", default=str(ROOT / "backend" / "tests" / "fixtures" / "replay"))
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--token", default=os.environ.get("BVL_TOKEN", ""))
    a = ap.parse_args(argv)
    recs = [r for r in sorted(Path(a.dir).glob("*.jsonl")) if r.with_suffix(".expected.json").is_file()
            or (a.update and r.is_file())]
    if not recs:
        print("no recordings with expected files")
        return 0
    for _ in range(40):  # wait up to 20 s for the backend
        try:
            call(a.base, "/api/health", a.token)
            break
        except OSError:
            time.sleep(0.5)
    else:
        print("FAIL backend: /api/health not reachable after 20 s")
        return 1
    failed = False
    for rec in recs:
        name, exp = rec.stem, rec.with_suffix(".expected.json")
        actual = run_one(rec, a.base, a.token)
        if a.update:
            exp.write_text(json.dumps(actual, indent=2) + "\n", encoding="utf-8")
            print(f"UPDATED {name}: {len(actual)} events")
            continue
        problems = compare(json.loads(exp.read_text(encoding="utf-8")), actual)
        failed |= bool(problems)
        print(f"FAIL {name}: {problems[0]}" if problems else f"OK {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
