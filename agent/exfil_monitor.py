"""Exfiltration monitor: sustained large upload to an untrusted destination (card C1.8, contract §11.2).

Host upload rate comes from ``psutil.net_io_counters``. The process is named by matching
established TCP connections to non-allowlisted addresses, ranked by the per-process I/O rate
(Windows counts network bytes in ``other_bytes``/``write_bytes``). When those counters show no
difference, the lowest pid with an untrusted connection is used (connection-only fallback).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import psutil

log = logging.getLogger("agent.exfil")
EMIT_EVERY_S = 10.0  # per-pid throttle while a spike continues


@dataclass
class ProcSample:
    pid: int
    name: str
    exe: str
    io_bytes: int  # io_counters().write_bytes + other_bytes


@dataclass
class Conn:
    pid: int
    remote_ip: str
    remote_port: int


class PsutilSources:
    def bytes_sent(self) -> int:
        return int(psutil.net_io_counters().bytes_sent)

    def processes(self, pids=None) -> dict[int, ProcSample]:
        """All processes, or only `pids` (the monitor passes the pids that have a TCP connection:
        io_counters() costs a few ms per process on Windows, too slow for every process each second)."""
        out: dict[int, ProcSample] = {}
        if pids is None:
            procs = psutil.process_iter(["pid", "name", "exe"])
        else:
            procs = []
            for pid in pids:
                try:
                    procs.append(psutil.Process(pid))
                except (psutil.Error, OSError):
                    continue
        for p in procs:
            try:
                with p.oneshot():
                    io = p.io_counters()
                    io_bytes = int(io.write_bytes) + int(getattr(io, "other_bytes", 0))  # Linux has no other_bytes
                    name = p.name()
                    try:
                        exe = p.exe()
                    except (psutil.AccessDenied, OSError):
                        exe = ""
                out[p.pid] = ProcSample(p.pid, name or "", exe or "", io_bytes)
            except (psutil.Error, ZeroDivisionError, OSError, AttributeError):
                continue
        return out

    def connections(self) -> list[Conn]:
        try:
            conns = psutil.net_connections(kind="tcp")
        except (psutil.Error, OSError):
            return []
        return [Conn(c.pid, str(c.raddr.ip), int(c.raddr.port)) for c in conns
                if c.status == psutil.CONN_ESTABLISHED and c.raddr and c.pid is not None]


class ExfilMonitor:
    def __init__(self, host: str, cfg: dict, allowlist, emit, sources=None, clock=time.time) -> None:
        self.host = host
        self.min_rate_bps = float(cfg.get("min_rate_bps", 2_000_000))
        self.sustain_s = float(cfg.get("sustain_s", 3))
        self.allowlist = allowlist
        self.emit = emit
        self.sources = sources or PsutilSources()
        self.clock = clock
        self._last_now: float | None = None
        self._last_sent = 0
        self._last_io: dict[int, int] = {}
        self._above_since: float | None = None
        self._sent_at_start = 0
        self._last_emit: dict[int, float] = {}

    def sample(self) -> None:
        now = self.clock()
        sent = self.sources.bytes_sent()
        conns = self.sources.connections()
        procs = self.sources.processes({c.pid for c in conns})
        if self._last_now is None:
            self._save(now, sent, procs)
            return
        try:
            self._check(now, sent, procs, conns)
        finally:
            self._save(now, sent, procs)

    def _save(self, now: float, sent: int, procs: dict) -> None:
        self._last_now, self._last_sent = now, sent
        self._last_io = {pid: s.io_bytes for pid, s in procs.items()}

    def _check(self, now: float, sent: int, procs: dict, conns: list) -> None:
        dt = now - self._last_now
        if dt <= 0:
            return
        host_rate = max(0.0, (sent - self._last_sent) / dt)
        proc_rate = {pid: max(0, s.io_bytes - self._last_io[pid]) / dt if pid in self._last_io else 0.0
                     for pid, s in procs.items()}

        if host_rate <= self.min_rate_bps:
            self._above_since = None
            return
        if self._above_since is None:
            self._above_since = now
            self._sent_at_start = self._last_sent
        if now - self._above_since < self.sustain_s:
            return

        by_pid: dict[int, Conn] = {}
        for c in conns:
            if c.pid not in by_pid and not self.allowlist.is_allowed(c.remote_ip):
                by_pid[c.pid] = c
        if not by_pid:
            log.info("upload above threshold but destination allowlisted")
            return

        pid = min(by_pid, key=lambda p: (-proc_rate.get(p, 0.0), p))
        if now - self._last_emit.get(pid, float("-inf")) < EMIT_EVERY_S:
            return
        self._last_emit[pid] = now
        conn = by_pid[pid]
        proc = procs.get(pid)
        name = proc.name if proc else f"pid {pid}"
        self.emit({
            "type": "net.upload_spike", "severity": "medium",
            "title": f"Upload spike from {name} to {conn.remote_ip}:{conn.remote_port}"[:80],
            "data": {"pid": pid, "process": name, "exe": proc.exe if proc else "",
                     "remote_ip": conn.remote_ip, "remote_port": conn.remote_port,
                     "rate_bps": int(proc_rate.get(pid) or host_rate),
                     "bytes_total": sent - self._sent_at_start, "allowlisted": False},
        })
