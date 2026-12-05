"""Record raw serial lines from every ESP32 to recordings/<scenario>-<HHMMSS>.jsonl (card A6.1).

Usage (repo root, Windows):
    .venv\\Scripts\\python.exe tools\\record_raw.py --scenario normal [--seconds 60] [--port COM5 ...]

Stops on Ctrl+C or after --seconds and prints the file path. Recordings are NOT
committed to git (contract §7): copy them to the team drive.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Record raw ESP32 serial lines to JSONL")
    ap.add_argument("--scenario", required=True, help="name, [a-z0-9_-]+ (e.g. s1-normal)")
    ap.add_argument("--seconds", type=float, default=None, help="stop after N seconds (default: Ctrl+C)")
    ap.add_argument("--port", action="append", help="only these ports (repeatable)")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--dir", default=str(ROOT / "recordings"))
    ap.add_argument("--calibration", default=str(ROOT / "data" / "calibration.json"),
                    help="copied next to the recording if it exists")
    args = ap.parse_args(argv)

    from bvl.ingest.recorder import RawRecorder
    from bvl.ingest.serial_source import SerialSource

    rec = RawRecorder(args.dir, calibration_path=args.calibration)
    try:
        path = rec.start(args.scenario)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"recording to {path}")

    loop = asyncio.new_event_loop()
    counts: dict[str, int] = {}

    def on_line(recv_ts: float, port: str, line: str) -> None:
        rec.write(recv_ts, port, line)
        counts[port] = counts.get(port, 0) + 1

    async def run() -> None:
        started = time.monotonic()
        next_report = started + 5.0
        while args.seconds is None or time.monotonic() - started < args.seconds:
            await asyncio.sleep(0.2)
            rec.flush()
            if time.monotonic() >= next_report:
                next_report += 5.0
                total = sum(counts.values())
                per_port = ", ".join(f"{p}={n}" for p, n in sorted(counts.items())) or "no lines yet"
                print(f"{total} lines ({per_port})")

    src = SerialSource(loop, on_line, baud=args.baud, only_ports=args.port, poll_s=1.0)
    src.start()
    try:
        loop.run_until_complete(run())
    except KeyboardInterrupt:
        pass
    finally:
        src.stop()
        loop.close()
        n = rec.stop()
    print(f"wrote {n} lines to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
