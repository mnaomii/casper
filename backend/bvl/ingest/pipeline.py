"""Ingest pipeline: parse raw serial lines and route each record (card A2.6).

Lines come from the serial source (A2.2), a replay (A2.5) or
``POST /api/ingest/lines``. Routing:

- ``CsiRecord``, ``HbRecord``, ``MmwRecord`` -> ``sensing.on_record(rec, recv_ts)``
- ``BadgeRecord`` -> ``bvl.rules.badge_vs_body.handle_badge_record(rec, emit)``  (D, contract §10.4)
- ``MgmtRecord`` -> ``bvl.rules.radio.handle_mgmt_record(rec, emit)``             (D)
- ``MgmtSumRecord`` -> ``bvl.rules.radio.handle_mgmtsum_record(rec, emit)``       (D)
- ``LogRecord`` -> logger ``bvl.fw`` and ``recent_logs``

D's hooks are resolved lazily on first use; if the module or function does
not exist yet, one warning is logged and the record is dropped (no-op).
Nothing raised by a hook or by the sensing engine ever escapes: ingest must
not die.
"""

from __future__ import annotations

import asyncio
import collections
import importlib
import logging
import time
from pathlib import Path
from typing import Callable

from bvl.ingest.parser import (
    BadgeRecord,
    CsiRecord,
    HbRecord,
    LogRecord,
    MgmtRecord,
    MgmtSumRecord,
    MmwRecord,
    Record,
    parse_line,
)

log = logging.getLogger("bvl.ingest")
fw_log = logging.getLogger("bvl.fw")

_HOOKS = {
    "badge": ("bvl.rules.badge_vs_body", "handle_badge_record"),
    "mgmt": ("bvl.rules.radio", "handle_mgmt_record"),
    "mgmtsum": ("bvl.rules.radio", "handle_mgmtsum_record"),
}

_LOG_LEVELS = {"I": logging.INFO, "W": logging.WARNING, "E": logging.ERROR}

_COUNT_KEYS = ("csi", "hb", "badge", "mgmt", "mgmtsum", "mmw", "log", "ignored")


def _noop(rec, emit) -> None:
    return None


def _resolve(module: str, name: str):
    """Import ``module`` and return its ``name``; a no-op (plus one warning) if missing."""
    try:
        fn = getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError) as exc:
        log.warning("record hook %s.%s not available (%s); those records are dropped", module, name, exc)
        return _noop
    if not callable(fn):
        log.warning("record hook %s.%s is not callable; those records are dropped", module, name)
        return _noop
    return fn


class IngestPipeline:
    def __init__(self, sensing, emit: Callable[[dict], None], *,
                 badge_hook=None, mgmt_hook=None, mgmtsum_hook=None):
        self.sensing = sensing
        self.emit = emit
        self._hooks: dict[str, Callable | None] = {"badge": badge_hook, "mgmt": mgmt_hook, "mgmtsum": mgmtsum_hook}
        self.counts: dict[str, int] = {k: 0 for k in _COUNT_KEYS}
        self.port_nodes: dict[str, int] = {}
        self.recent_logs: collections.deque = collections.deque(maxlen=200)
        self.recorder: object | None = None      # RawRecorder while recording (A6.1)
        self.recordings_dir: str | Path = "recordings"
        self.calibration_path: str | Path = "data/calibration.json"
        self._replay_flag: bool | None = None
        self._replay_src = None
        self._replay_task: asyncio.Task | None = None

    # ------------------------------------------------------------------ recording (A6.1)
    def record(self, action: str, scenario: str | None = None) -> str | None:
        """Backend ``POST /api/control/record``: start/stop raw recording.

        ``start`` returns the new file path (``ValueError`` for a bad scenario
        name); ``stop`` returns the path that was recorded, or ``None`` if
        nothing was recording.
        """
        if action == "start":
            from bvl.ingest.recorder import RawRecorder   # local import keeps pipeline light

            if self.recorder is not None:
                self.recorder.stop()
            rec = RawRecorder(self.recordings_dir, calibration_path=self.calibration_path)
            path = rec.start(scenario or "")
            self.recorder = rec
            return str(path)
        if action == "stop":
            rec, self.recorder = self.recorder, None
            if rec is None:
                return None
            rec.stop()
            path = getattr(rec, "path", None)
            return str(path) if path is not None else None
        raise ValueError(f"unknown record action {action!r}")

    # ------------------------------------------------------------------ hooks
    def _hook(self, kind: str):
        fn = self._hooks.get(kind)
        if fn is None:
            fn = _resolve(*_HOOKS[kind])
            self._hooks[kind] = fn
        return fn

    # ------------------------------------------------------------------ feeding
    def feed_line(self, recv_ts, port=None, line=None, origin: str = "live") -> Record | None:
        """Parse one raw line and route it. Returns the record or ``None``.

        Canonical call: ``feed_line(recv_ts, port, line, origin="live")``.
        Also accepts B's ``IngestGlue`` call order ``feed_line(line, recv_ts, origin)``.
        """
        if isinstance(recv_ts, str):          # feed_line(line, recv_ts=None, origin="live")
            line, recv_ts, maybe_origin = recv_ts, port, line
            port = "api"
            if isinstance(maybe_origin, str):
                origin = maybe_origin
        if recv_ts is None:
            recv_ts = time.time()
        if port is None:
            port = "api"
        if line is None:
            self.counts["ignored"] += 1
            return None

        if self.recorder is not None and origin == "live":      # replayed lines are not re-recorded
            try:
                self.recorder.write(recv_ts, port, line)
            except Exception:   # noqa: BLE001 - recording must never stop ingest
                log.exception("recorder.write failed")

        # A6.4: a replay is never presented as live. The flag stays "replay"
        # after the file ends until a live line arrives (errs on the safe side).
        if origin in ("replay", "live"):
            self._set_replay(origin == "replay")

        rec = parse_line(line)
        if rec is None:
            self.counts["ignored"] += 1
            return None

        node = getattr(rec, "node", None)
        if node is not None and self.port_nodes.get(port) != node:
            self.port_nodes[port] = node
            setter = getattr(self.sensing, "set_node_port", None)
            if setter is not None:
                try:
                    setter(node, port)
                except Exception:   # noqa: BLE001
                    log.exception("sensing.set_node_port failed")

        try:
            self._route(rec, recv_ts)
        except Exception:   # noqa: BLE001 - one bad record must not kill ingest
            log.exception("routing %s failed", type(rec).__name__)
        return rec

    def feed_lines(self, lines: list[str], *, origin: str = "live", recv_ts: float | None = None,
                   port: str = "api") -> int:
        """Feed several lines with one receive time; returns the number of parsed records."""
        ts = time.time() if recv_ts is None else recv_ts
        return sum(1 for line in lines if self.feed_line(ts, port, line, origin) is not None)

    def feed_replay_line(self, recv_ts: float, port: str, line: str) -> Record | None:
        """``on_line`` for :class:`~bvl.ingest.replay_source.ReplaySource` (A2.5)."""
        return self.feed_line(recv_ts, port, line, origin="replay")

    def _set_replay(self, flag: bool) -> None:
        if flag == self._replay_flag:
            return
        self._replay_flag = flag
        setter = getattr(self.sensing, "set_replay", None)
        if setter is not None:
            try:
                setter(flag)
            except Exception:   # noqa: BLE001
                log.exception("sensing.set_replay failed")

    # ------------------------------------------------------------------ mode (for B's IngestGlue)
    async def set_mode(self, mode: str, file: str | None = None) -> None:
        """Start/stop the file replay when B switches ``/api/control/mode``.

        ``replay`` needs ``file`` (a raw recording) and plays it at real speed
        through :meth:`feed_replay_line`, loading its calibration sidecar first.
        Any other mode stops a running replay. Pausing the serial source is
        B's side (``IngestGlue``).
        """
        await self.stop_replay()
        if mode != "replay":
            return
        if not file:
            raise ValueError("replay mode needs a recording file")
        from bvl.ingest.replay_source import ReplaySource   # local import keeps pipeline light

        self._replay_src = ReplaySource(file, self.feed_replay_line,
                                        calibration_loader=getattr(self.sensing, "load_calibration", None))
        self._set_replay(True)
        self._replay_task = asyncio.get_running_loop().create_task(self._replay_src.run())

    async def stop_replay(self) -> None:
        src, task = self._replay_src, self._replay_task
        self._replay_src = self._replay_task = None
        if src is not None:
            src.stop()
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):   # noqa: BLE001
                pass

    # ------------------------------------------------------------------ routing
    def _route(self, rec: Record, recv_ts: float) -> None:
        if isinstance(rec, CsiRecord):
            self.counts["csi"] += 1
            self._to_sensing(rec, recv_ts)
        elif isinstance(rec, HbRecord):
            self.counts["hb"] += 1
            self._to_sensing(rec, recv_ts)
        elif isinstance(rec, MmwRecord):
            self.counts["mmw"] += 1
            self._to_sensing(rec, recv_ts)
        elif isinstance(rec, BadgeRecord):
            self.counts["badge"] += 1
            self._hook("badge")(rec, self.emit)
        elif isinstance(rec, MgmtRecord):
            self.counts["mgmt"] += 1
            self._hook("mgmt")(rec, self.emit)
        elif isinstance(rec, MgmtSumRecord):
            self.counts["mgmtsum"] += 1
            self._hook("mgmtsum")(rec, self.emit)
        elif isinstance(rec, LogRecord):
            self.counts["log"] += 1
            self.recent_logs.append(rec)
            fw_log.log(_LOG_LEVELS.get(rec.level, logging.INFO), "node %d: %s", rec.node, rec.text)

    def _to_sensing(self, rec: Record, recv_ts: float) -> None:
        if self.sensing is not None:
            self.sensing.on_record(rec, recv_ts)
