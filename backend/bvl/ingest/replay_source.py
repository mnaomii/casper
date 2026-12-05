"""ReplaySource: play a raw recording through the live pipeline (card A2.5).

Lines are delivered with ``recv_ts = wall()`` at delivery time: the recorded
``t`` only paces the replay and is never used as a backend timestamp
(contract §16). Line ``i`` is due at ``start + (t_i - t_0) / speed`` on
``clock``; ``speed <= 0`` plays as fast as possible. If the recording has a
calibration sidecar and a ``calibration_loader`` is given, it is loaded
first so the replay uses the baseline it was recorded with.

B wires it as ``ReplaySource(path, pipeline.feed_replay_line,
calibration_loader=engine.load_calibration)``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Callable

from bvl.ingest.recorder import sidecar_path

log = logging.getLogger("bvl.replay")


def _read(path: Path) -> list[tuple[float, str, str]]:
    rows: list[tuple[float, str, str]] = []
    with path.open(encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                rows.append((float(obj["t"]), str(obj.get("port", "replay")), str(obj["line"])))
            except (ValueError, KeyError, TypeError):
                log.debug("skipping malformed line %d in %s", n, path)
    return rows


class ReplaySource:
    def __init__(self, path: str | Path, on_line: Callable[[float, str, str], None], *, speed: float = 1.0,
                 loop: bool = False, clock=time.monotonic, sleep=asyncio.sleep, wall=time.time,
                 calibration_loader: Callable[[Path], object] | None = None):
        self.path = Path(path)
        self.on_line = on_line
        self.speed = float(speed)
        self.loop = bool(loop)
        self.clock = clock
        self.sleep = sleep
        self.wall = wall
        self.calibration_loader = calibration_loader
        self.done = False
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    async def run(self) -> int:
        delivered = 0
        try:
            rows = _read(self.path)
            side = sidecar_path(self.path)
            if self.calibration_loader is not None and side.is_file():
                self.calibration_loader(side)
            if not rows:
                return 0
            while not self._stop:
                t0 = rows[0][0]
                start = self.clock()
                for t, port, line in rows:
                    if self._stop:
                        break
                    if self.speed > 0:
                        delay = start + (t - t0) / self.speed - self.clock()
                        if delay > 0:
                            await self.sleep(delay)
                            if self._stop:
                                break
                    self.on_line(self.wall(), port, line)
                    delivered += 1
                if not self.loop:
                    break
            return delivered
        finally:
            self.done = True
