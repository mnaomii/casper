"""Serial throughput check for the 4 sensing nodes (card A1.10).

Usage (repo root, Windows):
    .venv\\Scripts\\python.exe tools\\serial_stats.py --seconds 30 [--min-rate 40] [--baud 921600] [--port COM5 ...]

Collects every line from every ESP32 for ``--seconds``, prints per-node line
rates, the 12 directed CSI link rates and the malformed count, then ``PASS`` or
``FAIL <reasons>`` (exit code 0 / 1).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from bvl.ingest import parser as _parser  # noqa: E402

NODES = (0, 1, 2, 3)
DIRECTED = [f"{src}->{node}" for src in NODES for node in NODES if src != node]
_DROP_PREFIXES = ("dropped", "csi_drop")


def summarise(items: list[tuple[float, str, str]], seconds: float) -> dict:
    """``items`` = ``[(recv_ts, port, line)]`` -> per-node / per-directed-link rates and error counts."""
    seconds = float(seconds) if seconds and seconds > 0 else 1.0
    port_node: dict[str, int] = {}
    port_lines: dict[str, int] = {}
    csi: dict[int, int] = {}
    hb: dict[int, int] = {}
    directed = {key: 0 for key in DIRECTED}
    malformed = ok = dropped = 0

    for _ts, port, line in items:
        port_lines[port] = port_lines.get(port, 0) + 1
        before = _parser.STATS["malformed"]
        rec = _parser.parse_line(line)
        if _parser.STATS["malformed"] > before:
            malformed += 1
            continue
        if rec is None:
            continue
        ok += 1
        node = getattr(rec, "node", None)
        if node is not None:
            port_node.setdefault(port, int(node))
        if isinstance(rec, _parser.CsiRecord):
            csi[rec.node] = csi.get(rec.node, 0) + 1
            key = f"{rec.src}->{rec.node}"
            directed[key] = directed.get(key, 0) + 1
        elif isinstance(rec, _parser.HbRecord):
            hb[rec.node] = hb.get(rec.node, 0) + 1
        elif isinstance(rec, _parser.LogRecord) and rec.text.strip().lower().startswith(_DROP_PREFIXES):
            dropped += 1

    lines_by_node: dict[int, int] = {}
    for port, n in port_lines.items():
        if port in port_node:
            lines_by_node[port_node[port]] = lines_by_node.get(port_node[port], 0) + n
    nodes = sorted(set(NODES) | set(lines_by_node) | set(csi) | set(hb))
    per_node = {n: {"lines_per_s": round(lines_by_node.get(n, 0) / seconds, 2),
                    "csi_per_s": round(csi.get(n, 0) / seconds, 2),
                    "hb": hb.get(n, 0)} for n in nodes}
    return {
        "per_node": per_node,
        "per_link_directed": {key: round(count / seconds, 2) for key, count in directed.items()},
        "malformed": malformed, "ok": ok, "fw_dropped_logs": dropped,
    }


def verdict(summary: dict, min_rate: float = 40.0, max_malformed_pct: float = 1.0) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    rates = summary.get("per_link_directed") or {}
    for key in DIRECTED:
        rate = float(rates.get(key, 0.0))
        if rate < min_rate:
            reasons.append(f"link {key} at {rate:.1f} Hz < {min_rate:g}")
    total = summary.get("ok", 0) + summary.get("malformed", 0)
    pct = 100.0 * summary.get("malformed", 0) / total if total else 0.0
    if pct > max_malformed_pct:
        reasons.append(f"malformed {summary.get('malformed', 0)} lines = {pct:.2f} % > {max_malformed_pct:g} %")
    if summary.get("fw_dropped_logs", 0) > 0:
        reasons.append(f"firmware reported drops ({summary['fw_dropped_logs']} LOG lines)")
    return (not reasons, reasons)


def format_table(summary: dict) -> str:
    out = ["node  lines/s  csi/s   hb"]
    for n, row in summary["per_node"].items():
        out.append(f"N{n:<4} {row['lines_per_s']:>7.1f} {row['csi_per_s']:>6.1f} {row['hb']:>4}")
    out.append("")
    out.append("directed link rates (Hz):")
    keys = list(summary["per_link_directed"])
    for i in range(0, len(keys), 4):
        out.append("  ".join(f"{k}: {summary['per_link_directed'][k]:5.1f}" for k in keys[i:i + 4]))
    out.append("")
    out.append(f"ok {summary['ok']}  malformed {summary['malformed']}  fw_dropped_logs {summary['fw_dropped_logs']}")
    return "\n".join(out)


class _Collector:
    def __init__(self):
        self.items: list[tuple[float, str, str]] = []
        self._lock = threading.Lock()

    def __call__(self, recv_ts: float, port: str, line: str) -> None:
        with self._lock:
            self.items.append((recv_ts, port, line))

    def snapshot(self) -> list[tuple[float, str, str]]:
        with self._lock:
            return list(self.items)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure serial throughput of the sensing nodes (A1.10)")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--min-rate", type=float, default=40.0)
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--port", action="append", help="only these ports (repeatable)")
    args = ap.parse_args(argv)

    from bvl.ingest.serial_source import SerialSource

    loop = asyncio.new_event_loop()
    collector = _Collector()
    src = SerialSource(loop, collector, baud=args.baud, only_ports=args.port, poll_s=1.0)
    src.start()
    print(f"collecting for {args.seconds:g} s ...")
    started = time.monotonic()
    try:
        loop.run_until_complete(asyncio.sleep(args.seconds))
    except KeyboardInterrupt:
        pass
    finally:
        src.stop()
        loop.close()
    elapsed = min(args.seconds, time.monotonic() - started)
    summary = summarise(collector.snapshot(), elapsed)
    print(format_table(summary))
    ok, reasons = verdict(summary, min_rate=args.min_rate)
    print("PASS" if ok else "FAIL " + "; ".join(reasons))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
