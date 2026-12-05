"""Raw serial line recorder (card A6.1): the stage fallback starts here.

Writes every raw line (junk included) as JSONL ``{"t", "port", "line"}`` to
``recordings/<scenario>-<HHMMSS>.jsonl``, flushing at least once per second.
If an empty-room calibration file exists when recording starts, it is copied
next to the recording as ``<recording>.calibration.json`` so the replay can
use the same baseline.

``recordings/`` is NOT in git (contract §7): share recordings via the team
drive; they can hold raw MAC addresses.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import shutil
import threading
import time
from pathlib import Path

_SCENARIO_RE = re.compile(r"^[a-z0-9_-]+$")


def sidecar_path(recording: str | Path) -> Path:
    """``recordings/x.jsonl`` -> ``recordings/x.jsonl.calibration.json``."""
    recording = Path(recording)
    return recording.with_name(recording.name + ".calibration.json")


class RawRecorder:
    def __init__(self, directory: str | Path = "recordings", clock=time.time,
                 calibration_path: str | Path = "data/calibration.json"):
        self.directory = Path(directory)
        self.clock = clock
        self.calibration_path = Path(calibration_path)
        self.path: Path | None = None
        self._fh = None
        self._count = 0
        self._last_flush = 0.0
        self._lock = threading.Lock()

    @property
    def is_recording(self) -> bool:
        return self._fh is not None

    def start(self, scenario: str) -> Path:
        if not isinstance(scenario, str) or not _SCENARIO_RE.match(scenario):
            raise ValueError(f"scenario must match [a-z0-9_-]+, got {scenario!r}")
        if self.is_recording:
            self.stop()
        stamp = _dt.datetime.fromtimestamp(self.clock()).strftime("%H%M%S")
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{scenario}-{stamp}.jsonl"
        n = 1
        while path.exists():                      # same scenario twice in one second
            path = self.directory / f"{scenario}-{stamp}-{n}.jsonl"
            n += 1
        with self._lock:
            self._fh = path.open("w", encoding="utf-8", newline="\n")
            self.path = path
            self._count = 0
            self._last_flush = self.clock()
        if self.calibration_path.is_file():
            shutil.copyfile(self.calibration_path, sidecar_path(path))
        return path

    def write(self, recv_ts: float, port: str, line: str) -> None:
        with self._lock:
            if self._fh is None:
                return
            self._fh.write(json.dumps({"t": recv_ts, "port": port, "line": line}) + "\n")
            self._count += 1
            now = self.clock()
            if now - self._last_flush >= 1.0:
                self._fh.flush()
                self._last_flush = now

    def flush(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.flush()
                self._last_flush = self.clock()

    def stop(self) -> int:
        with self._lock:
            if self._fh is None:
                return 0
            self._fh.flush()
            self._fh.close()
            self._fh = None
            return self._count
