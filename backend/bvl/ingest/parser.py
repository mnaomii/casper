"""Serial line parser (contract §10.1, §10.2).

``parse_line(str)`` turns one serial line from an ESP32 node into a typed,
immutable record, or returns ``None`` for lines that are not ours (boot text,
ESP-IDF logs) or that are garbled. It never raises.

``STATS`` counts what happened to every line: ``ok``, ``ignored`` (empty or
unknown record type) and ``malformed`` (known type, bad content).
"""

from __future__ import annotations

import logging
import string
from dataclasses import dataclass

log = logging.getLogger("bvl.parser")


@dataclass(frozen=True)
class CsiRecord:
    node: int
    src: int
    seq: int
    rssi: int
    noise_floor: int
    rate: int
    sig_mode: int
    mcs: int
    cwb: int
    channel: int
    ts_us: int
    first_word_invalid: int
    len: int
    hex: str


@dataclass(frozen=True)
class HbRecord:
    node: int
    ts_us: int
    uptime_s: int
    free_heap: int
    tx_ok: int
    tx_fail: int
    rx_probe: int
    channel: int
    chip: str
    fw: str


@dataclass(frozen=True)
class BadgeRecord:
    node: int
    ts_us: int
    uid_hex: str


@dataclass(frozen=True)
class MgmtRecord:
    node: int
    ts_us: int
    subtype: str
    rssi: int
    addr1: str
    addr2: str
    addr3: str
    reason: int


@dataclass(frozen=True)
class MgmtSumRecord:
    node: int
    ts_us: int
    deauth: int
    disassoc: int
    dropped: int


@dataclass(frozen=True)
class MmwRecord:
    node: int
    ts_us: int
    state: int
    move_cm: int
    move_energy: int
    still_cm: int
    still_energy: int


@dataclass(frozen=True)
class LogRecord:
    node: int
    level: str
    text: str


Record = CsiRecord | HbRecord | BadgeRecord | MgmtRecord | MgmtSumRecord | MmwRecord | LogRecord

STATS: dict[str, int] = {"ok": 0, "ignored": 0, "malformed": 0}

_HEX = frozenset(string.hexdigits)
_UPPER_HEX = frozenset("0123456789ABCDEF")
_MGMT_SUBTYPES = frozenset({"DEAUTH", "DISASSOC"})
_LOG_LEVELS = frozenset({"I", "W", "E"})

# Number of comma-separated fields per record type, including the type itself.
_FIELD_COUNT = {
    "CSI": 15,
    "HB": 11,
    "BADGE": 4,
    "MGMT": 9,
    "MGMTSUM": 6,
    "MMW": 8,
}


class _Malformed(ValueError):
    pass


def reset_stats() -> None:
    for key in STATS:
        STATS[key] = 0


def _node(value: str) -> int:
    n = int(value)
    if not 0 <= n <= 3:
        raise _Malformed(f"node out of range: {n}")
    return n


def _is_hex(value: str, allowed=_HEX) -> bool:
    return bool(value) and all(c in allowed for c in value)


def _parse_csi(f: list[str]) -> CsiRecord:
    node = _node(f[1])
    src = int(f[2])
    if src != -1 and not 0 <= src <= 3:
        raise _Malformed(f"src out of range: {src}")
    ints = [int(x) for x in f[3:14]]
    seq, rssi, noise_floor, rate, sig_mode, mcs, cwb, channel, ts_us, fwi, n_bytes = ints
    if fwi not in (0, 1):
        raise _Malformed("first_word_invalid must be 0 or 1")
    hex_str = f[14]
    if n_bytes < 0 or len(hex_str) != 2 * n_bytes or not _is_hex(hex_str):
        raise _Malformed("hex does not match len")
    return CsiRecord(node, src, seq, rssi, noise_floor, rate, sig_mode, mcs, cwb, channel,
                     ts_us, fwi, n_bytes, hex_str)


def _parse_hb(f: list[str]) -> HbRecord:
    node = _node(f[1])
    ts_us, uptime_s, free_heap, tx_ok, tx_fail, rx_probe, channel = (int(x) for x in f[2:9])
    chip, fw = f[9], f[10]
    if not chip or not fw:
        raise _Malformed("empty chip or fw")
    return HbRecord(node, ts_us, uptime_s, free_heap, tx_ok, tx_fail, rx_probe, channel, chip, fw)


def _parse_badge(f: list[str]) -> BadgeRecord:
    node = _node(f[1])
    ts_us = int(f[2])
    uid = f[3]
    if not _is_hex(uid, _UPPER_HEX):
        raise _Malformed("uid_hex must be uppercase hex")
    return BadgeRecord(node, ts_us, uid)


def _parse_mgmt(f: list[str]) -> MgmtRecord:
    node = _node(f[1])
    ts_us = int(f[2])
    subtype = f[3]
    if subtype not in _MGMT_SUBTYPES:
        raise _Malformed(f"bad subtype {subtype!r}")
    rssi = int(f[4])
    reason = int(f[8])
    return MgmtRecord(node, ts_us, subtype, rssi, f[5], f[6], f[7], reason)


def _parse_mgmtsum(f: list[str]) -> MgmtSumRecord:
    node = _node(f[1])
    ts_us, deauth, disassoc, dropped = (int(x) for x in f[2:6])
    return MgmtSumRecord(node, ts_us, deauth, disassoc, dropped)


def _parse_mmw(f: list[str]) -> MmwRecord:
    node = _node(f[1])
    ts_us, state, move_cm, move_energy, still_cm, still_energy = (int(x) for x in f[2:8])
    return MmwRecord(node, ts_us, state, move_cm, move_energy, still_cm, still_energy)


_PARSERS = {
    "CSI": _parse_csi,
    "HB": _parse_hb,
    "BADGE": _parse_badge,
    "MGMT": _parse_mgmt,
    "MGMTSUM": _parse_mgmtsum,
    "MMW": _parse_mmw,
}


def _parse_log(line: str) -> LogRecord:
    f = line.split(",", 3)
    if len(f) != 4:
        raise _Malformed("LOG needs 4 fields")
    node = _node(f[1])
    level = f[2]
    if level not in _LOG_LEVELS:
        raise _Malformed(f"bad log level {level!r}")
    return LogRecord(node, level, f[3])


def parse_line(line: str) -> Record | None:
    """Parse one serial line. Returns a record or ``None``; never raises."""
    if not isinstance(line, str):
        STATS["malformed"] += 1
        return None
    line = line.strip()
    if not line:
        STATS["ignored"] += 1
        return None

    rtype = line.split(",", 1)[0]
    if rtype != "LOG" and rtype not in _PARSERS:
        STATS["ignored"] += 1
        log.debug("ignored line: %.80s", line)
        return None

    try:
        if rtype == "LOG":
            rec = _parse_log(line)
        else:
            fields = line.split(",")
            if len(fields) != _FIELD_COUNT[rtype]:
                raise _Malformed(f"{rtype} expects {_FIELD_COUNT[rtype]} fields, got {len(fields)}")
            rec = _PARSERS[rtype](fields)
    except (ValueError, IndexError) as exc:
        STATS["malformed"] += 1
        log.debug("malformed %s line (%s): %.80s", rtype, exc, line)
        return None

    STATS["ok"] += 1
    return rec
