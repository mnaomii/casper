"""Serial source: read every ESP32 serial port, reconnect, send commands (card A2.2).

One discovery thread polls the port list; every matching port gets its own
reader thread that reads lines and hands ``(recv_ts, port, line)`` to the
asyncio loop with ``loop.call_soon_threadsafe``. A port that fails (board
unplugged) is closed and its thread ends; the discovery thread reopens it
when it shows up again. Boards are identified by the ``node`` field of their
lines, never by COM number (contract §10.1).

Relay mode (card A1.11): one USB board (node 0) re-emits the lines of nodes 1..3,
so one port carries several node ids. A port counts as the smallest node id it
reported in the last ``NODE_WINDOW_S`` seconds (node 0 for the relay hub), and
``send_to_node(n, cmd)`` for a node that is only relayed writes ``TO <n> <cmd>``
to the hub, which forwards it over ESP-NOW.

HUMAN check (run from ``backend/``)::

    python -m bvl.ingest.serial_source --seconds 10 [--port COM5]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import threading
import time
from typing import Callable

import serial
import serial.tools.list_ports

log = logging.getLogger("bvl.serial")

ESP_VIDS = {0x10C4, 0x1A86, 0x303A, 0x0403}   # CP210x, CH340, Espressif native, FTDI

_NODE_PREFIXES = ("CSI,", "HB,", "BADGE,")
NODE_WINDOW_S = 10.0    # a node id not seen on a port for this long is forgotten (e.g. after `ID`)


class _Port:
    def __init__(self, device: str, ser):
        self.device = device
        self.ser = ser
        self.open = True
        self.node: int | None = None
        self.seen: dict[int, float] = {}    # node id -> last monotonic time seen on this port
        self.lines = 0
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None


class SerialSource:
    def __init__(self, loop: asyncio.AbstractEventLoop,
                 on_line: Callable[[float, str, str], None],
                 *, baud: int = 921600, vids: set[int] = ESP_VIDS, only_ports: list[str] | None = None,
                 list_ports=serial.tools.list_ports.comports, opener=serial.Serial, poll_s: float = 2.0):
        self._loop = loop
        self._on_line = on_line
        self._baud = baud
        self._vids = set(vids)
        self._only = set(only_ports) if only_ports else None
        self._list_ports = list_ports
        self._opener = opener
        self._poll_s = poll_s
        self._ports: dict[str, _Port] = {}
        self._ports_lock = threading.Lock()
        self._stop = threading.Event()
        self._discovery: threading.Thread | None = None

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self._discovery and self._discovery.is_alive():
            return
        self._stop.clear()
        self._discovery = threading.Thread(target=self._discover_loop, name="bvl-serial-discovery", daemon=True)
        self._discovery.start()

    def stop(self) -> None:
        self._stop.set()
        if self._discovery:
            self._discovery.join(timeout=2.0)
        with self._ports_lock:
            ports = list(self._ports.values())
        for p in ports:
            self._close(p)
        for p in ports:
            if p.thread and p.thread is not threading.current_thread():
                p.thread.join(timeout=1.0)

    # ------------------------------------------------------------------ commands
    def broadcast_command(self, cmd: str) -> int:
        with self._ports_lock:
            ports = [p for p in self._ports.values() if p.open]
        return sum(1 for p in ports if self._write(p, cmd))

    def send_to_node(self, node: int, cmd: str) -> bool:
        with self._ports_lock:
            ports = [p for p in self._ports.values() if p.open]
        direct = [p for p in ports if p.node == node]
        if direct:
            return any(self._write(p, cmd) for p in direct)
        # Relay mode: the node is only heard through a hub (node 0); the hub forwards `TO <n> <cmd>`.
        now = time.monotonic()
        relayed = [p for p in ports if p.node == 0 and now - p.seen.get(node, -1e9) <= NODE_WINDOW_S]
        return any(self._write(p, f"TO {node} {cmd.strip()}") for p in relayed)

    def node_for_port(self, port: str) -> int | None:
        p = self._ports.get(port)
        return p.node if p else None

    def status(self) -> dict[str, dict]:
        with self._ports_lock:
            return {name: {"open": p.open, "node": p.node, "lines": p.lines} for name, p in self._ports.items()}

    # ------------------------------------------------------------------ internals
    def _write(self, p: _Port, cmd: str) -> bool:
        data = (cmd.rstrip("\r\n") + "\n").encode("ascii", errors="replace")
        try:
            with p.lock:
                p.ser.write(data)
            return True
        except (serial.SerialException, OSError) as exc:
            log.warning("write to %s failed: %s", p.device, exc)
            return False

    def _wanted(self, info) -> bool:
        device = getattr(info, "device", None)
        if not device:
            return False
        if self._only is not None:
            return device in self._only
        return getattr(info, "vid", None) in self._vids

    def _discover_loop(self) -> None:
        while not self._stop.is_set():
            try:
                infos = list(self._list_ports())
            except Exception:   # noqa: BLE001 - discovery must never die
                log.exception("listing serial ports failed")
                infos = []
            for info in infos:
                if self._stop.is_set():
                    break
                if not self._wanted(info):
                    continue
                device = info.device
                with self._ports_lock:
                    current = self._ports.get(device)
                    if current is not None and current.open:
                        continue
                self._open(device, current)
            self._stop.wait(self._poll_s)

    def _open(self, device: str, previous: _Port | None) -> None:
        try:
            ser = self._opener(device, self._baud, timeout=0.5)
        except (serial.SerialException, OSError, ValueError) as exc:
            log.debug("cannot open %s: %s", device, exc)
            return
        p = _Port(device, ser)
        if previous is not None:
            p.lines = previous.lines
            p.node = previous.node
            p.seen = dict(previous.seen)
        p.thread = threading.Thread(target=self._read_loop, args=(p,), name=f"bvl-serial-{device}", daemon=True)
        with self._ports_lock:
            self._ports[device] = p
        log.info("opened %s", device)
        p.thread.start()

    def _close(self, p: _Port) -> None:
        p.open = False
        try:
            p.ser.close()
        except Exception:   # noqa: BLE001
            pass

    def _learn_node(self, p: _Port, line: str) -> None:
        if not line.startswith(_NODE_PREFIXES):
            return
        parts = line.split(",", 2)
        if len(parts) < 2:
            return
        try:
            node = int(parts[1])
        except ValueError:
            return
        now = time.monotonic()
        p.seen[node] = now
        if node != p.node:
            p.seen = {n: t for n, t in p.seen.items() if now - t <= NODE_WINDOW_S}
            best = min(p.seen)
            if best != p.node:
                if p.node is not None:
                    log.info("%s now reports node %d (was %d)", p.device, best, p.node)
                p.node = best

    def _read_loop(self, p: _Port) -> None:
        while not self._stop.is_set() and p.open:
            try:
                raw = p.ser.readline()
            except (serial.SerialException, OSError, TypeError) as exc:
                log.warning("%s lost: %s", p.device, exc)
                break
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip("\r\n").strip()
            if not line:
                continue
            recv_ts = time.time()
            self._learn_node(p, line)
            p.lines += 1
            try:
                self._loop.call_soon_threadsafe(self._on_line, recv_ts, p.device, line)
            except RuntimeError:   # loop closed
                break
        self._close(p)


def main(argv: list[str] | None = None) -> int:
    from bvl.ingest import parser as bvl_parser

    ap = argparse.ArgumentParser(description="Print lines from every ESP32 serial port")
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--port", action="append", help="only these ports (repeatable)")
    ap.add_argument("--baud", type=int, default=921600)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    loop = asyncio.new_event_loop()

    def on_line(recv_ts: float, port: str, line: str) -> None:
        bvl_parser.parse_line(line)
        print(f"{port} {line}")

    src = SerialSource(loop, on_line, baud=args.baud, only_ports=args.port, poll_s=1.0)
    src.start()
    try:
        loop.run_until_complete(asyncio.sleep(args.seconds))
    except KeyboardInterrupt:
        pass
    finally:
        src.stop()
        loop.close()
    print("status:", src.status())
    print("parser:", dict(bvl_parser.STATS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
