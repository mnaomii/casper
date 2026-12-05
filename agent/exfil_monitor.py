"""Exfiltration monitor: sustained large upload to an untrusted destination (card C1.8, contract §11.2).

Host upload rate comes from ``psutil.net_io_counters``. The process is named from its established
TCP connections to untrusted addresses (not allowlisted, not loopback, not the agent itself):

1. Per-connection bytes sent, from Windows TCP extended statistics (``GetPerTcpConnectionEStats``,
   needs the elevated agent). The pid whose untrusted connections send the most wins. If those
   connections together send less than half the threshold, the spike is going somewhere trusted
   (an allowlisted backup, Windows Update ...) and nothing is reported.
2. Without those statistics (not elevated, IPv6, other OS): the per-process I/O rate, then the lowest
   pid (connection-only fallback). On Windows 11 the I/O counters do not include socket traffic
   (measured on DESK-01 during C1.12), so this fallback can name the wrong process.
"""

from __future__ import annotations

import ctypes
import ipaddress
import logging
import os
import socket
import struct
import sys
import time
from dataclasses import dataclass

import psutil

log = logging.getLogger("agent.exfil")
EMIT_EVERY_S = 10.0  # per-pid throttle while a spike continues
UNKNOWN_WAIT_S = 3.0  # new untrusted connections without byte counts yet: wait this long before falling back


@dataclass
class ProcSample:
    pid: int
    name: str
    exe: str
    io_bytes: int  # io_counters().write_bytes + other_bytes


@dataclass(frozen=True)
class Conn:
    pid: int
    remote_ip: str
    remote_port: int
    local_ip: str = ""
    local_port: int = 0

    @property
    def key(self) -> tuple:
        return self.pid, self.local_ip, self.local_port, self.remote_ip, self.remote_port


def _is_local(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_loopback or addr.is_unspecified


# ------------------------------------------------------------------ Windows TCP extended statistics
_ESTAB = 5          # MIB_TCP_STATE_ESTAB
_ESTATS_DATA = 1    # TCP_ESTATS_TYPE.TcpConnectionEstatsData
_ACCESS_DENIED = 5


class _TcpRow(ctypes.Structure):  # MIB_TCPROW (addresses and ports in network byte order)
    _fields_ = [("dwState", ctypes.c_uint32), ("dwLocalAddr", ctypes.c_uint32), ("dwLocalPort", ctypes.c_uint32),
                ("dwRemoteAddr", ctypes.c_uint32), ("dwRemotePort", ctypes.c_uint32)]


class _DataRw(ctypes.Structure):  # TCP_ESTATS_DATA_RW_v0
    _fields_ = [("EnableCollection", ctypes.c_ubyte)]


class _DataRod(ctypes.Structure):  # TCP_ESTATS_DATA_ROD_v0
    _fields_ = [("DataBytesOut", ctypes.c_uint64), ("DataSegsOut", ctypes.c_uint64),
                ("DataBytesIn", ctypes.c_uint64), ("DataSegsIn", ctypes.c_uint64),
                ("SegsOut", ctypes.c_uint64), ("SegsIn", ctypes.c_uint64),
                ("SoftErrors", ctypes.c_uint32), ("SoftErrorReason", ctypes.c_uint32),
                ("SndUna", ctypes.c_uint32), ("SndNxt", ctypes.c_uint32), ("SndMax", ctypes.c_uint32),
                ("ThruBytesAcked", ctypes.c_uint64), ("RcvNxt", ctypes.c_uint32),
                ("ThruBytesReceived", ctypes.c_uint64)]


def _tcp_row(c: Conn) -> _TcpRow | None:
    try:
        local, remote = socket.inet_aton(c.local_ip), socket.inet_aton(c.remote_ip)
    except OSError:
        return None  # IPv6 or empty: no IPv4 row
    return _TcpRow(_ESTAB, struct.unpack("<I", local)[0], socket.htons(c.local_port),
                   struct.unpack("<I", remote)[0], socket.htons(c.remote_port))


class TcpEStats:
    """Cumulative bytes sent per IPv4 connection. ``bytes_out`` returns None when unavailable."""

    def __init__(self) -> None:
        self.ok = sys.platform == "win32"
        self._enabled: set[tuple] = set()
        self._api = None
        if self.ok:
            try:
                self._api = ctypes.WinDLL("iphlpapi.dll")
            except (OSError, AttributeError):
                self.ok = False

    def bytes_out(self, conns: list[Conn]) -> dict[tuple, int] | None:
        if not self.ok:
            return None
        out: dict[tuple, int] = {}
        alive = set()
        for c in conns:
            row = _tcp_row(c)
            if row is None:
                continue
            alive.add(c.key)
            if c.key not in self._enabled:
                rw = _DataRw(1)
                rc = self._api.SetPerTcpConnectionEStats(ctypes.byref(row), _ESTATS_DATA, ctypes.byref(rw), 0,
                                                         ctypes.sizeof(rw), 0)
                if rc == _ACCESS_DENIED:
                    log.warning("TCP statistics need an elevated agent: naming the process by I/O counters")
                    self.ok = False
                    return None
                if rc != 0:
                    continue  # connection gone in between
                self._enabled.add(c.key)
            rod = _DataRod()
            rc = self._api.GetPerTcpConnectionEStats(ctypes.byref(row), _ESTATS_DATA, None, 0, 0, None, 0, 0,
                                                     ctypes.byref(rod), 0, ctypes.sizeof(rod))
            if rc == 0:
                out[c.key] = int(rod.DataBytesOut)
        self._enabled &= alive
        return out


class PsutilSources:
    def __init__(self) -> None:
        self.estats = TcpEStats()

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
        return [Conn(c.pid, str(c.raddr.ip), int(c.raddr.port), str(c.laddr.ip), int(c.laddr.port))
                for c in conns if c.status == psutil.CONN_ESTABLISHED and c.raddr and c.pid is not None]

    def conn_bytes_out(self, conns: list[Conn]) -> dict[tuple, int] | None:
        return self.estats.bytes_out(conns)


class ExfilMonitor:
    def __init__(self, host: str, cfg: dict, allowlist, emit, sources=None, clock=time.time,
                 self_pid: int | None = None) -> None:
        self.host = host
        self.min_rate_bps = float(cfg.get("min_rate_bps", 2_000_000))
        self.sustain_s = float(cfg.get("sustain_s", 3))
        self.allowlist = allowlist
        self.emit = emit
        self.sources = sources or PsutilSources()
        self.clock = clock
        self.self_pid = os.getpid() if self_pid is None else self_pid
        self._last_now: float | None = None
        self._last_sent = 0
        self._last_io: dict[int, int] = {}
        self._last_conn_bytes: dict[tuple, int] | None = None
        self._conn_bytes: dict[tuple, int] | None = None
        self._above_since: float | None = None
        self._unknown_since: float | None = None
        self._sent_at_start = 0
        self._last_emit: dict[int, float] = {}

    def sample(self) -> None:
        now = self.clock()
        sent = self.sources.bytes_sent()
        conns = self.sources.connections()
        procs = self.sources.processes({c.pid for c in conns})
        per_conn = getattr(self.sources, "conn_bytes_out", None)
        self._conn_bytes = per_conn(conns) if per_conn is not None else None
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
        self._last_conn_bytes = self._conn_bytes

    def _untrusted(self, c: Conn) -> bool:
        return (c.pid not in (0, self.self_pid) and not _is_local(c.remote_ip)
                and not self.allowlist.is_allowed(c.remote_ip))

    def _conn_rates(self, dt: float) -> dict[tuple, float] | None:
        now_b, last_b = self._conn_bytes, self._last_conn_bytes
        if now_b is None or last_b is None:
            return None
        return {k: max(0, n - last_b[k]) / dt for k, n in now_b.items() if k in last_b}

    def _pick_by_connection(self, now: float, untrusted: list[Conn], rates: dict[tuple, float]):
        """(pid, conn, rate), "wait", "trusted", or None (no usable numbers: use the old ranking)."""
        per_pid: dict[int, list] = {}  # pid -> [rate sum, busiest conn, its rate]
        unknown = False
        for c in untrusted:
            r = rates.get(c.key)
            if r is None:
                unknown = True
                continue
            entry = per_pid.setdefault(c.pid, [0.0, c, -1.0])
            entry[0] += r
            if r > entry[2]:
                entry[1], entry[2] = c, r
        if per_pid:
            pid = min(per_pid, key=lambda p: (-per_pid[p][0], p))
            if per_pid[pid][0] >= self.min_rate_bps / 2:
                self._unknown_since = None
                return pid, per_pid[pid][1], per_pid[pid][0]
        if unknown:  # a connection opened in the last second has no byte count yet
            if self._unknown_since is None:
                self._unknown_since = now
            return "wait" if now - self._unknown_since < UNKNOWN_WAIT_S else None
        self._unknown_since = None
        return "trusted"

    def _check(self, now: float, sent: int, procs: dict, conns: list) -> None:
        dt = now - self._last_now
        if dt <= 0:
            return
        host_rate = max(0.0, (sent - self._last_sent) / dt)
        proc_rate = {pid: max(0, s.io_bytes - self._last_io[pid]) / dt if pid in self._last_io else 0.0
                     for pid, s in procs.items()}

        if host_rate <= self.min_rate_bps:
            self._above_since = None
            self._unknown_since = None
            return
        if self._above_since is None:
            self._above_since = now
            self._sent_at_start = self._last_sent
        if now - self._above_since < self.sustain_s:
            return

        untrusted = [c for c in conns if self._untrusted(c)]
        if not untrusted:
            log.info("upload above threshold but destination allowlisted")
            return

        rates = self._conn_rates(dt)
        choice = self._pick_by_connection(now, untrusted, rates) if rates is not None else None
        if choice == "wait":
            return
        if choice == "trusted":
            log.info("upload above threshold but destination allowlisted "
                     "(untrusted connections send less than half the threshold)")
            return
        if choice is not None:
            pid, conn, rate = choice
        else:
            by_pid: dict[int, Conn] = {}
            for c in untrusted:
                by_pid.setdefault(c.pid, c)
            pid = min(by_pid, key=lambda p: (-proc_rate.get(p, 0.0), p))
            conn, rate = by_pid[pid], proc_rate.get(pid) or host_rate

        if now - self._last_emit.get(pid, float("-inf")) < EMIT_EVERY_S:
            return
        self._last_emit[pid] = now
        proc = procs.get(pid)
        name = proc.name if proc else f"pid {pid}"
        self.emit({
            "type": "net.upload_spike", "severity": "medium",
            "title": f"Upload spike from {name} to {conn.remote_ip}:{conn.remote_port}"[:80],
            "data": {"pid": pid, "process": name, "exe": proc.exe if proc else "",
                     "remote_ip": conn.remote_ip, "remote_port": conn.remote_port,
                     "rate_bps": int(rate),
                     "bytes_total": sent - self._sent_at_start, "allowlisted": False},
        })
