"""Operator console: press keys while someone walks; labels are saved next to a raw recording (card A7.1).

Usage (repo root):
    python tools/eval/label_session.py --scenario NAME [--dir recordings] [--no-record] [--port COM5 ...]

Keys: 1 door, 2 desk, 3 workbench, 4 rack, 0 empty, i in, o out, t tailgate, f foil on, r foil removed,
5 count0, 6 count1, 7 count2plus, s still on, d still off, b badge tap, q quit.
Output: ``<dir>/<NAME>-<HHMMSS>.labels.jsonl``, one ``{"t": <time.time()>, "label": ...}`` per line.
Zone labels hold from that moment until the next zone label; ``in``/``out`` are point events; so are ``tailgate`` (the next two crossings are two people on one badge), ``foil_on`` and ``foil_off`` (board wrapped / unwrapped in foil).
Count labels (ML2, #368) hold like zone labels: ``count0`` / ``count1`` / ``count2plus`` people inside until the
next count key (``0`` empty also means ``count0``). ``still_on`` / ``still_off`` mark someone keeping still.
``badge`` (key b) is a point event: the operator presses it when an authorised walker would swipe (0-5 s before crossing).
Unattended (up to 2 h by default): ``--unattended --label 0 --hours N`` needs no keyboard, writes the label (``0`` = empty, count 0) at the start of every segment, rotates raw + label files every ``--segment-min`` minutes and exits after N hours.
Unless ``--no-record`` the raw serial lines go to ``<NAME>-<HHMMSS>.jsonl`` (same stem, same clock).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

KEYMAP: dict[str, str] = {
    "1": "door", "2": "desk", "3": "workbench", "4": "rack", "0": "empty", "i": "in", "o": "out",
    "t": "tailgate", "f": "foil_on", "r": "foil_off",
    "5": "count0", "6": "count1", "7": "count2plus", "s": "still_on", "d": "still_off",
    "b": "badge",
}
QUIT_KEY = "q"
UNATTENDED_KEYS = ("0", "1", "2", "3", "4", "5", "6", "7")  # zone and count keys only, no point events
_SCENARIO_RE = re.compile(r"^[a-z0-9_-]+$")


def labels_path_for(directory: str | Path, scenario: str, clock: Callable[[], float] = time.time) -> Path:
    stamp = _dt.datetime.fromtimestamp(clock()).strftime("%H%M%S")
    return Path(directory) / f"{scenario}-{stamp}.labels.jsonl"


def labels_path_from_raw(raw_path: str | Path) -> Path:
    raw = Path(raw_path)
    return raw.with_name(raw.name[: -len(".jsonl")] + ".labels.jsonl") if raw.name.endswith(".jsonl") \
        else raw.with_name(raw.name + ".labels.jsonl")


def run(key_source: Iterable[str], clock: Callable[[], float], labels_path: str | Path,
        on_label: Callable[[dict], None] | None = None, out=None) -> dict[str, int]:
    """Read keys until ``q`` (or the source ends); append one JSON line per known key. Returns counts."""
    out = out if out is not None else sys.stdout
    path = Path(labels_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with path.open("a", encoding="utf-8") as fh:
        for key in key_source:
            key = (key or "").strip().lower()[:1]
            if key == QUIT_KEY:
                break
            label = KEYMAP.get(key)
            if label is None:
                continue
            item = {"t": clock(), "label": label}
            fh.write(json.dumps(item) + "\n")
            fh.flush()
            counts[label] = counts.get(label, 0) + 1
            if on_label is not None:
                on_label(item)
            summary = "  ".join(f"{name}={counts[name]}" for name in KEYMAP.values() if name in counts)
            print(f"[{label:>9}]  {summary}", file=out, flush=True)
    return counts


def run_unattended(label_key: str, hours: float, make_recording: Callable[[], object] | None,
                   labels_dir: str | Path, scenario: str, segment_s: float = 3600.0,
                   clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep,
                   out=None) -> list[Path]:
    """No keyboard: write ``label_key``'s label at the start of each segment, restart the writer every
    ``segment_s`` seconds (a crash loses at most one segment), stop after ``hours``. Returns label files."""
    out = out if out is not None else sys.stdout
    label = KEYMAP.get(label_key) if label_key in UNATTENDED_KEYS else None
    if label is None:
        raise ValueError(f"unknown label key {label_key!r}")
    end = clock() + hours * 3600.0
    files: list[Path] = []
    while clock() < end:
        recording = make_recording() if make_recording is not None else None
        try:
            if recording is not None:
                recording.start()
                path = labels_path_from_raw(recording.path)
            else:
                path = labels_path_for(labels_dir, scenario, clock)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"t": clock(), "label": label}) + "\n")
            files.append(path)
            print(f"segment -> {path}", file=out, flush=True)
            sleep(max(0.0, min(segment_s, end - clock())))
        finally:
            if recording is not None:
                recording.stop()
    return files


def console_keys() -> Iterator[str]:
    """Single key presses on Windows (msvcrt), one line per key elsewhere."""
    try:
        import msvcrt  # type: ignore[import-not-found]
    except ImportError:
        while True:
            try:
                line = input()
            except EOFError:
                return
            yield line[:1] if line else ""
    else:
        while True:
            yield msvcrt.getwch()


class _Recording:
    """RawRecorder + SerialSource running in a background asyncio loop thread."""

    def __init__(self, directory: str, scenario: str, ports: list[str] | None, baud: int):
        import asyncio
        import threading

        sys.path.insert(0, str(ROOT / "backend"))
        from bvl.ingest.recorder import RawRecorder
        from bvl.ingest.serial_source import SerialSource

        self.rec = RawRecorder(directory, calibration_path=str(ROOT / "data" / "calibration.json"))
        self.path = self.rec.start(scenario)
        self.loop = asyncio.new_event_loop()
        self.src = SerialSource(self.loop, self.rec.write, baud=baud, only_ports=ports, poll_s=1.0)
        self._thread = threading.Thread(target=self._run, name="label-session-loop", daemon=True)

    def _run(self) -> None:
        import asyncio

        asyncio.set_event_loop(self.loop)

        async def flusher():
            while True:
                await asyncio.sleep(0.5)
                self.rec.flush()

        self.loop.create_task(flusher())
        self.loop.run_forever()

    def start(self) -> None:
        self.src.start()
        self._thread.start()

    def stop(self) -> int:
        self.src.stop()
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=2.0)
        return self.rec.stop()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Label a walking session with key presses (A7.1)")
    ap.add_argument("--scenario", required=True, help="name, [a-z0-9_-]+")
    ap.add_argument("--dir", default=str(ROOT / "recordings"))
    ap.add_argument("--no-record", action="store_true", help="labels only, no raw serial recording")
    ap.add_argument("--port", action="append", help="only these serial ports (repeatable)")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--unattended", action="store_true", help="no keyboard: fixed label, hourly file rotation")
    ap.add_argument("--label", default="0", help="unattended: zone/count key to write (default 0 = empty)")
    ap.add_argument("--hours", type=float, default=2.0, help="unattended: run time in hours (default 2, max needed)")
    ap.add_argument("--segment-min", type=float, default=60.0, help="unattended: minutes per file")
    args = ap.parse_args(argv)
    if not _SCENARIO_RE.match(args.scenario):
        print("error: scenario must match [a-z0-9_-]+", file=sys.stderr)
        return 2

    if args.unattended:
        if args.label not in UNATTENDED_KEYS:
            print("error: --label must be one of " + " ".join(UNATTENDED_KEYS), file=sys.stderr)
            return 2
        factory = None if args.no_record else (lambda: _Recording(args.dir, args.scenario, args.port, args.baud))
        try:
            files = run_unattended(args.label, args.hours, factory, args.dir, args.scenario, args.segment_min * 60)
        except KeyboardInterrupt:
            files = []
        print(f"done: {len(files)} segments")
        return 0

    recording = None
    if args.no_record:
        labels_path = labels_path_for(args.dir, args.scenario)
    else:
        recording = _Recording(args.dir, args.scenario, args.port, args.baud)
        labels_path = labels_path_from_raw(recording.path)
        recording.start()
        print(f"recording raw lines to {recording.path}")
    print(f"labels -> {labels_path}")
    print("keys: " + ", ".join(f"{k}={v}" for k, v in KEYMAP.items()) + ", q=quit")
    try:
        counts = run(console_keys(), time.time, labels_path)
    except KeyboardInterrupt:
        counts = {}
    finally:
        if recording is not None:
            n = recording.stop()
            print(f"wrote {n} raw lines to {recording.path}")
    print(f"done: {sum(counts.values())} labels in {labels_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
