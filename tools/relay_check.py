"""One-shot check of the 4-node ESP-NOW relay setup (card A1.11, delivery option b).

Usage (repo root, Windows; node 0 on USB, nodes 1..3 on power banks):
    .venv\\Scripts\\python.exe tools\\relay_check.py [--listen 5] [--port COM5] [--rate 20] [--channel 11]

Steps:
  1. listen  ``--listen`` s: which nodes send HB / CSI lines, the CSI rate of each
     directed link, the channel each node reports, ``relay_drop`` warnings;
  2. ping    ``PING`` to node 0 directly and ``TO <n> PING`` (via node 0) to nodes 1..3,
     expecting ``LOG,<n>,I,PONG`` from each;
  3. rate    only with ``--rate R``: ``RATE R`` to node 0 (forwarded to all), expecting
     ``ACK RATE R`` from all 4;
  4. channel only with ``--channel C``: ``CH C`` likewise. An ``ACK CH`` from nodes 1..3
     may be lost (they switch first), so this step re-pings them on the new channel instead.

Prints a table and ``PASS`` or ``FAIL <reasons>`` (exit code 0 / 1). Works without
relay mode too (4 boards on 4 USB ports): ``PING`` then goes to each port directly.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import threading
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from bvl.ingest import parser as _parser  # noqa: E402

NODES = (0, 1, 2, 3)


class Collector:
    """Thread-safe ``on_line`` callback for SerialSource: keeps ``(recv_ts, port, line)``."""

    def __init__(self):
        self.items: list[tuple[float, str, str]] = []
        self._lock = threading.Lock()

    def __call__(self, recv_ts: float, port: str, line: str) -> None:
        with self._lock:
            self.items.append((recv_ts, port, line))

    def since(self, index: int) -> list[tuple[float, str, str]]:
        with self._lock:
            return list(self.items[index:])

    def __len__(self) -> int:
        with self._lock:
            return len(self.items)


def listen_summary(items: list[tuple[float, str, str]], seconds: float) -> dict:
    """Per node: HB count, CSI lines/s as receiver, reported channel(s); per directed link: Hz."""
    seconds = float(seconds) if seconds and seconds > 0 else 1.0
    nodes = {n: {"hb": 0, "csi": 0, "channels": set(), "ports": set()} for n in NODES}
    links: dict[str, int] = {f"{s}->{d}": 0 for s in NODES for d in NODES if s != d}
    relay_drop = 0
    for _ts, port, line in items:
        rec = _parser.parse_line(line)
        node = getattr(rec, "node", None)
        if rec is None or node not in nodes:
            continue
        row = nodes[node]
        row["ports"].add(port)
        if isinstance(rec, _parser.HbRecord):
            row["hb"] += 1
            row["channels"].add(rec.channel)
        elif isinstance(rec, _parser.CsiRecord):
            row["csi"] += 1
            row["channels"].add(rec.channel)
            key = f"{rec.src}->{rec.node}"
            links[key] = links.get(key, 0) + 1
        elif isinstance(rec, _parser.LogRecord) and rec.text.startswith("relay_drop"):
            relay_drop += 1
    for row in nodes.values():
        row["csi_per_s"] = round(row.pop("csi") / seconds, 1)
    return {"nodes": nodes, "links": {k: round(v / seconds, 1) for k, v in links.items()},
            "relay_drop": relay_drop}


def _hub_port(summary: dict) -> str | None:
    ports = summary["nodes"][0]["ports"]
    return sorted(ports)[0] if ports else None


def _node_port(summary: dict, n: int) -> str | None:
    ports = summary["nodes"][n]["ports"]
    return sorted(ports)[0] if ports else None


def _has_log(items, node: int, text: str) -> bool:
    for _ts, _port, line in items:
        rec = _parser.parse_line(line)
        if isinstance(rec, _parser.LogRecord) and rec.node == node and rec.text.strip() == text:
            return True
    return False


class Checker:
    """Runs the steps against ``write(port, cmd)``; ``wait(seconds)`` lets lines arrive."""

    def __init__(self, collector: Collector, write: Callable[[str, str], bool],
                 wait: Callable[[float], None], reply_timeout: float = 2.0):
        self.c = collector
        self.write = write
        self.wait = wait
        self.reply_timeout = reply_timeout
        self.reasons: list[str] = []
        self.results: dict[str, dict[int, str]] = {}

    def _route(self, summary: dict, n: int, cmd: str) -> tuple[str | None, str]:
        """Port + command line that reach node ``n``: its own port, else ``TO n`` via node 0."""
        own = _node_port(summary, n)
        hub = _hub_port(summary)
        if own is not None and own != hub:
            return own, cmd
        if n == 0:
            return hub, cmd
        return hub, f"TO {n} {cmd}"

    def _expect(self, start: int, node: int, text: str) -> bool:
        deadline = self.reply_timeout
        step = 0.1
        waited = 0.0
        while True:
            if _has_log(self.c.since(start), node, text):
                return True
            if waited >= deadline:
                return False
            self.wait(step)
            waited += step

    def ping(self, summary: dict, step: str = "ping") -> None:
        res = self.results.setdefault(step, {})
        for n in NODES:
            port, line = self._route(summary, n, "PING")
            if port is None:
                res[n] = "no port"
                self.reasons.append(f"{step}: no serial path to node {n}")
                continue
            start = len(self.c)
            if not self.write(port, line):
                res[n] = "write failed"
                self.reasons.append(f"{step}: write to {port} failed")
                continue
            if self._expect(start, n, "PONG"):
                res[n] = "OK"
            else:
                res[n] = "no PONG"
                self.reasons.append(f"{step}: node {n} did not answer `{line}`")

    def set_all(self, summary: dict, name: str, value: int) -> None:
        """``RATE``/``CH`` to node 0 (forwarded in relay mode) or to every own port otherwise."""
        cmd = f"{name} {value}"
        res = self.results.setdefault(name.lower(), {})
        hub = _hub_port(summary)
        ports = {_node_port(summary, n) for n in NODES} - {None}
        start = len(self.c)
        targets = sorted(ports) if len(ports) > 1 else ([hub] if hub else [])
        if not targets:
            self.reasons.append(f"{name.lower()}: no serial port")
            return
        for port in targets:
            self.write(port, cmd)
        self.wait(self.reply_timeout)
        got = self.c.since(start)
        for n in NODES:
            if _has_log(got, n, f"ACK {cmd}"):
                res[n] = "OK"
            elif name == "CH" and n != 0:
                res[n] = "no ACK (ok if re-ping passes)"
            else:
                res[n] = "no ACK"
                self.reasons.append(f"{name.lower()}: node {n} did not ACK `{cmd}`")

    def check_listen(self, summary: dict, min_rate: float) -> None:
        for n, row in summary["nodes"].items():
            if row["hb"] == 0 and row["csi_per_s"] == 0:
                self.reasons.append(f"listen: nothing heard from node {n}")
        chans = set().union(*(row["channels"] for row in summary["nodes"].values()))
        if len(chans) > 1:
            self.reasons.append(f"listen: nodes report different channels {sorted(chans)}")
        for key, hz in summary["links"].items():
            if hz < min_rate:
                self.reasons.append(f"listen: link {key} at {hz:g} Hz < {min_rate:g}")
        if summary["relay_drop"]:
            self.reasons.append(f"listen: {summary['relay_drop']} relay_drop warnings")


def format_report(summary: dict, results: dict[str, dict[int, str]]) -> str:
    out = ["node  port(s)        hb  csi/s  channel"]
    for n, row in summary["nodes"].items():
        ports = ",".join(sorted(row["ports"])) or "-"
        chans = ",".join(str(c) for c in sorted(row["channels"])) or "-"
        out.append(f"N{n:<4} {ports:<14} {row['hb']:>3} {row['csi_per_s']:>6.1f}  {chans}")
    out.append("")
    out.append("directed link rates (Hz):")
    keys = list(summary["links"])
    for i in range(0, len(keys), 4):
        out.append("  ".join(f"{k}: {summary['links'][k]:5.1f}" for k in keys[i:i + 4]))
    for step, res in results.items():
        out.append("")
        out.append(f"{step}: " + "  ".join(f"N{n} {res.get(n, '-')}" for n in NODES))
    return "\n".join(out)


def run(collector: Collector, write, wait, *, listen_s: float, min_rate: float,
        rate: int | None = None, channel: int | None = None) -> tuple[bool, str]:
    start = len(collector)
    wait(listen_s)
    summary = listen_summary(collector.since(start), listen_s)
    chk = Checker(collector, write, wait)
    chk.check_listen(summary, min_rate)
    chk.ping(summary)
    if rate is not None:
        chk.set_all(summary, "RATE", rate)
    if channel is not None:
        chk.set_all(summary, "CH", channel)
        wait(0.5)
        chk.ping(summary, step="ping after CH")
    report = format_report(summary, chk.results)
    verdict = "PASS" if not chk.reasons else "FAIL " + "; ".join(chk.reasons)
    return not chk.reasons, report + "\n\n" + verdict


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check the 4-node relay setup (A1.11)")
    ap.add_argument("--listen", type=float, default=5.0, help="seconds to listen before the commands")
    ap.add_argument("--min-rate", type=float, default=16.0, help="minimum Hz per directed CSI link (relay runs at 20)")
    ap.add_argument("--rate", type=int, help="also send RATE <hz> and expect 4 ACKs")
    ap.add_argument("--channel", type=int, help="also send CH <c> and re-ping on the new channel")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--port", action="append", help="only these ports (repeatable)")
    args = ap.parse_args(argv)

    import serial

    from bvl.ingest.serial_source import SerialSource

    loop = asyncio.new_event_loop()
    collector = Collector()
    src = SerialSource(loop, collector, baud=args.baud, only_ports=args.port, poll_s=0.5)

    def write(port: str, cmd: str) -> bool:
        p = src._ports.get(port)     # noqa: SLF001 - a tool, not backend code
        if p is None or not p.open:
            return False
        try:
            return src._write(p, cmd)   # noqa: SLF001
        except serial.SerialException:
            return False

    def wait(seconds: float) -> None:
        loop.run_until_complete(asyncio.sleep(seconds))

    src.start()
    wait(1.5)   # let the ports open
    print(f"listening {args.listen:g} s, then commands ...")
    try:
        ok, text = run(collector, write, wait, listen_s=args.listen, min_rate=args.min_rate,
                       rate=args.rate, channel=args.channel)
    finally:
        src.stop()
        loop.close()
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
