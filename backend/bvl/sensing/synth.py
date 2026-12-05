"""Deterministic synthetic CSI / HB line generator (card A2.7).

Produces fake serial lines in the exact contract §10.2 format for scripted
"room situations" (empty room, someone at the door, in a zone, walking in or
out, tailgating), plus ``drive()`` which feeds those lines into a sensing
engine on simulated time. Every Python sensing card is tested with it, no
board needed.

The signal model is deliberately simple and binary (a link is quiet or
"moving"); it proves code paths, not accuracy. Accuracy numbers come from real
recordings (A7). Nothing here reads the wall clock.

CLI (run from ``backend/``)::

    python -m bvl.sensing.synth --scenario in --out recordings/synth-in.jsonl [--seed 0]
    python -m bvl.sensing.synth --fixture
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from bvl.ingest.parser import parse_line

LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]


@dataclass(frozen=True)
class Segment:
    t0: float       # seconds relative to start
    t1: float
    pattern: str


PATTERNS: dict[str, dict[str, float]] = {   # link id -> motion depth (0 = quiet)
    "quiet": {},
    "outside": {"0-3": 0.20},
    "door": {"0-3": 0.20, "0-2": 0.12, "1-3": 0.12},
    "desk": {"0-1": 0.20, "0-2": 0.12, "1-3": 0.12},
    "workbench": {"1-2": 0.20, "0-2": 0.12, "1-3": 0.12},
    "rack": {"2-3": 0.20, "0-2": 0.12, "1-3": 0.12},
}

SCENARIOS: dict[str, tuple[list[Segment], float]] = {
    "empty": ([], 40.0),
    "in": ([Segment(5, 5.6, "outside"), Segment(5.6, 6.2, "door"), Segment(6.2, 14, "desk")], 25.0),
    "in_out": ([Segment(5, 5.6, "outside"), Segment(5.6, 6.2, "door"), Segment(6.2, 15, "desk"),
                Segment(15, 15.6, "outside")], 30.0),
    "zone_desk": ([Segment(5, 25, "desk")], 30.0),
    "zone_door": ([Segment(5, 25, "door")], 30.0),
    "zone_workbench": ([Segment(5, 25, "workbench")], 30.0),
    "zone_rack": ([Segment(5, 25, "rack")], 30.0),
    "tailgate_gap": ([Segment(5, 5.6, "outside"), Segment(5.6, 6.2, "door"), Segment(6.2, 30, "desk"),
                      Segment(10, 10.6, "outside"), Segment(10.6, 11.2, "door")], 40.0),
    "tailgate_merge": ([Segment(5, 5.6, "outside"), Segment(5.6, 6.2, "door"),
                        Segment(6.2, 6.8, "outside"), Segment(6.8, 7.4, "door"),
                        Segment(7.4, 30, "desk")], 40.0),
}

# Useful LLTF positions (A2.3): 1..26 and 38..63. DC (0) and guard (27..37) stay zero.
_USEFUL_POS = np.array(list(range(1, 27)) + list(range(38, 64)))

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "csi_lines.txt"


def _link_id(a: int, b: int) -> str:
    return f"{min(a, b)}-{max(a, b)}"


def _depth(link: str, rel_t: float, segments: list[Segment]) -> float:
    depth = 0.0
    for seg in segments:
        if seg.t0 <= rel_t < seg.t1:
            depth = max(depth, PATTERNS[seg.pattern].get(link, 0.0))
    return depth


def _muted(node: int, rel_t: float, mute: dict[int, tuple[float, float]] | None) -> bool:
    if not mute or node not in mute:
        return False
    t0, t1 = mute[node]
    return t0 <= rel_t < t1


def synth_lines(segments: list[Segment], duration_s: float, *, rate_hz: float = 50.0, seed: int = 0,
                start_ts: float = 1000.0, noise: float = 0.01, nodes=(0, 1, 2, 3),
                mute: dict[int, tuple[float, float]] | None = None) -> list[tuple[float, str]]:
    """Return ``[(t, line), ...]`` sorted by ``t`` (absolute seconds from ``start_ts``)."""
    for seg in segments:
        if seg.pattern not in PATTERNS:
            raise ValueError(f"unknown pattern {seg.pattern!r}")
    rng = np.random.default_rng(seed)
    nodes = tuple(nodes)
    streams = [(src, node) for src in nodes for node in nodes if src != node]
    n_streams = len(streams)
    p = _USEFUL_POS.astype(np.float64)
    # Fixed per-stream phases, drawn once in stream order.
    thetas = [rng.uniform(0.0, 2 * math.pi, size=_USEFUL_POS.size) for _ in streams]

    out: list[tuple[float, str]] = []
    n_packets = int(math.ceil(duration_s * rate_hz)) + 1
    for si, (src, node) in enumerate(streams):
        link = _link_id(src, node)
        base = 60.0 + 25.0 * np.sin(0.37 * p + 1.3 * si)
        cos_t, sin_t = np.cos(thetas[si]), np.sin(thetas[si])
        offset = si / (n_streams * rate_hz)
        for k in range(n_packets):
            rel = k / rate_hz + offset
            if rel >= duration_s:
                break
            t = start_ts + rel
            depth = _depth(link, rel, segments)
            amp = base * (1.0 + depth * np.sin(2 * math.pi * 1.5 * t + 0.9 * p))
            amp = amp * (1.0 + noise * rng.standard_normal(_USEFUL_POS.size))
            rssi = -40 - 2 * abs(node - src) + int(rng.integers(-1, 2))
            if _muted(node, rel, mute) or _muted(src, rel, mute):
                continue
            buf = np.zeros(128, dtype=np.int16)
            buf[2 * _USEFUL_POS] = np.clip(np.rint(amp * sin_t), -127, 127)       # imag
            buf[2 * _USEFUL_POS + 1] = np.clip(np.rint(amp * cos_t), -127, 127)   # real
            hex_str = (buf.astype(np.int8).view(np.uint8)).tobytes().hex()
            ts_us = int((t - start_ts) * 1e6) & 0xFFFFFFFF
            out.append((t, f"CSI,{node},{src},{k},{rssi},-92,11,1,0,0,11,{ts_us},0,128,{hex_str}"))

    n_hb = int(math.ceil(duration_s))
    for node in nodes:
        for j in range(n_hb):
            rel = float(j)
            if rel >= duration_s or _muted(node, rel, mute):
                continue
            t = start_ts + rel
            tx_ok = int(j * rate_hz)
            ts_us = int(rel * 1e6) & 0xFFFFFFFF
            out.append((t, f"HB,{node},{ts_us},{j},180000,{tx_ok},0,{3 * tx_ok},11,esp32,0.1.0"))

    out.sort(key=lambda item: item[0])
    return out


def drive(engine, timed_lines: list[tuple[float, str]], *, tick_s: float = 0.1,
          until: float | None = None) -> float:
    """Feed lines into ``engine`` on simulated time; returns the last tick time.

    Before each line, ``engine.tick(t)`` is called for every tick time
    ``first_t + k*tick_s`` (integer counter) that is ``<=`` the line time.
    """
    if not timed_lines:
        return until if until is not None else 0.0
    first_t = timed_lines[0][0]
    k = 0
    last_tick = first_t

    def tick_time(i: int) -> float:
        return first_t + i * tick_s

    for t, line in timed_lines:
        while tick_time(k) <= t:
            last_tick = tick_time(k)
            engine.tick(last_tick)
            k += 1
        rec = parse_line(line)
        if rec is not None:
            engine.on_record(rec, t)

    end = until if until is not None else timed_lines[-1][0]
    while tick_time(k) <= end:
        last_tick = tick_time(k)
        engine.tick(last_tick)
        k += 1
    return last_tick


def write_jsonl(timed_lines, path, port: str = "SYNTH") -> None:
    """Write lines in the raw recording format of A6.1: ``{"t", "port", "line"}`` per line."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for t, line in timed_lines:
            fh.write(json.dumps({"t": t, "port": port, "line": line}) + "\n")


def fixture_lines() -> list[str]:
    """The 13 lines of ``backend/tests/fixtures/csi_lines.txt``."""
    csi = [line for _, line in synth_lines([], 0.2, seed=1) if line.startswith("CSI,")]
    hb = next(line for _, line in synth_lines([], 0.2, seed=1) if line.startswith("HB,"))
    fields = csi[3].split(",")
    fields[12] = "1"                       # first_word_invalid
    return [
        *csi[:3],
        ",".join(fields),
        hb,
        "BADGE,0,123456,04A1B2C3",
        "MGMT,1,123456,DEAUTH,-60,aa:bb:cc:dd:ee:ff,11:22:33:44:55:66,11:22:33:44:55:66,7",
        "MGMTSUM,1,123456,12,0,3",
        "MMW,0,123456,2,0,0,85,40",
        "LOG,2,I,PONG",
        "rst:0x1 (POWERON_RESET)",
        "CSI,1,0",
        "CSI,9,0,1,-45,-92,11,1,0,0,11,1,0,2,0102",
    ]


def write_fixture(path: Path = FIXTURE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(fixture_lines()) + "\n", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Synthetic CSI/HB line generator")
    ap.add_argument("--scenario", choices=sorted(SCENARIOS))
    ap.add_argument("--out", help="output JSONL path")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--fixture", action="store_true", help="rewrite backend/tests/fixtures/csi_lines.txt")
    args = ap.parse_args(argv)
    if args.fixture:
        write_fixture()
        print(f"wrote {FIXTURE_PATH}")
        return 0
    if not args.scenario or not args.out:
        ap.error("--scenario and --out are required (or use --fixture)")
    segments, duration = SCENARIOS[args.scenario]
    lines = synth_lines(segments, duration, seed=args.seed)
    write_jsonl(lines, args.out)
    print(f"wrote {len(lines)} lines to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
