"""Estimated motion position and its path (card A1.16): display and forensics only, never drives a rule.

- ``centre``: the dashboard dot. z-weighted mean of the link midpoints; a link counts with
  ``min(z, z_cap) - z_floor`` when that is positive (same as ``dashboard/js/logic.js`` ``motionCentre``).
  The cap keeps one very stable link, whose z shoots to 100+ on any movement, from dragging the dot.
  A dot needs at least ``min_links`` (2) links above the floor: one link only says "something moved somewhere
  along me", and in the diamond layout the C6-CAM link's midpoint is the room centre, so single-link noise
  put the dot exactly in the middle (7 % of the positions recorded on 2026-12-06, mostly with no zone).
- ``TrackFeed`` also requires the motion gate the zone classifier uses (sum of z clipped to 0..20 at least
  ``sensing.zone_gate_sum``), so the dot appears only when the zones see motion too.
- ``Smoother``: weighted mean of the positions of the last ``window_s`` seconds, each weighted by its
  frame's total weight, so a strong moment counts more than one just over the floor. A frame without
  motion clears the history, so the next movement does not start dragged from old positions.
- ``TrackRecorder``: smoothed positions to ``data/track-YYYYMMDD.jsonl`` (one line per position, local date)
  plus the last ``keep_s`` seconds in memory; ``points(t0, t1)`` reads them back for the incident report.
  ``tools/purge.py`` removes old files with the other ``*.jsonl`` under ``data/``.
- ``TrackFeed``: the glue the app ticks with the sensing fragment at every state broadcast.
"""

from __future__ import annotations

import json
import math
import time
from collections import deque
from pathlib import Path

Z_FLOOR = 2.0
Z_CAP = 20.0
MIN_WEIGHT = 1.0        # below this summed weight there is no dot (as the dashboard)
MIN_LINKS = 2           # a single link cannot place a position


def node_positions(room_cfg: dict) -> dict[str, tuple[float, float]]:
    out = {}
    for n, c in (room_cfg.get("nodes") or {}).items():
        pos = (c or {}).get("pos")
        if pos and len(pos) == 2:
            out[str(n)] = (float(pos[0]), float(pos[1]))
    return out


def centre(link_z: dict, nodes: dict[str, tuple[float, float]], z_floor: float = Z_FLOOR,
           z_cap: float = Z_CAP, min_links: int = MIN_LINKS) -> tuple[float, float, float, float] | None:
    """(x, y, weight, spread) of the z-weighted link midpoints, or None below the noise floor or with fewer
    than ``min_links`` links above it."""
    pts = []
    for link, z in (link_z or {}).items():
        if z is None:
            continue
        a, _, b = str(link).partition("-")
        if a not in nodes or b not in nodes:
            continue
        w = min(float(z), z_cap) - z_floor
        if w > 0:
            (ax, ay), (bx, by) = nodes[a], nodes[b]
            pts.append((w, (ax + bx) / 2, (ay + by) / 2))
    total = sum(p[0] for p in pts)
    if total < MIN_WEIGHT or len(pts) < min_links:
        return None
    x = sum(w * px for w, px, _ in pts) / total
    y = sum(w * py for w, _, py in pts) / total
    spread = math.sqrt(sum(w * ((px - x) ** 2 + (py - y) ** 2) for w, px, py in pts) / total)
    return x, y, total, spread


class Smoother:
    def __init__(self, window_s: float = 1.0):
        self.window_s = max(0.0, float(window_s))
        self._hist: deque[tuple[float, float, float, float]] = deque()   # (t, x, y, w)

    def update(self, t: float, frame: tuple[float, float, float, float] | None) -> tuple[float, float] | None:
        if frame is None:
            self._hist.clear()
            return None
        x, y, w = frame[0], frame[1], frame[2]
        self._hist.append((t, x, y, w))
        while self._hist and self._hist[0][0] < t - self.window_s - 1e-9:
            self._hist.popleft()
        total = sum(h[3] for h in self._hist)
        return (sum(h[1] * h[3] for h in self._hist) / total, sum(h[2] * h[3] for h in self._hist) / total)


class TrackRecorder:
    def __init__(self, data_dir: Path | str, *, keep_s: float = 1800.0):
        self.data_dir = Path(data_dir)
        self.keep_s = float(keep_s)
        self._mem: deque[dict] = deque()
        self._fh = None
        self._fh_day: str | None = None

    def path_for(self, ts: float) -> Path:
        return self.data_dir / f"track-{time.strftime('%Y%m%d', time.localtime(ts))}.jsonl"

    def append(self, ts: float, x: float, y: float, zone: str | None = None) -> None:
        rec = {"ts": round(float(ts), 3), "x": round(float(x), 3), "y": round(float(y), 3), "zone": zone}
        self._mem.append(rec)
        while self._mem and self._mem[0]["ts"] < ts - self.keep_s:
            self._mem.popleft()
        day = time.strftime("%Y%m%d", time.localtime(ts))
        try:
            if self._fh is None or self._fh_day != day:
                self.close()
                self.data_dir.mkdir(parents=True, exist_ok=True)
                self._fh = self.path_for(ts).open("a", encoding="utf-8")
                self._fh_day = day
            self._fh.write(json.dumps(rec) + "\n")
        except OSError:
            self.close()            # the in-memory track still works; the next append retries the file

    def flush(self) -> None:
        if self._fh is not None:
            try:
                self._fh.flush()
            except OSError:
                self.close()

    def close(self) -> None:
        if self._fh is not None:
            try:
                self._fh.close()
            except OSError:
                pass
        self._fh = None
        self._fh_day = None

    def points(self, t0: float, t1: float) -> list[dict]:
        """Positions with t0 <= ts <= t1: from memory when it covers t0, else from the day files."""
        if self._mem and self._mem[0]["ts"] <= t0:
            return [r for r in self._mem if t0 <= r["ts"] <= t1]
        self.flush()
        last = time.strftime("%Y%m%d", time.localtime(t1))
        out, days, t = [], [], t0
        while True:                                  # every local day from t0's to t1's
            d = time.strftime("%Y%m%d", time.localtime(t))
            if d not in days:
                days.append(d)
            if d >= last:
                break
            t += 86400
        for d in days:
            p = self.data_dir / f"track-{d}.jsonl"
            if not p.exists():
                continue
            with p.open(encoding="utf-8") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if t0 <= r.get("ts", -1) <= t1:
                        out.append(r)
        return out


class TrackFeed:
    """Every state broadcast: link z from the sensing fragment -> dot -> smoothed -> recorded."""

    def __init__(self, room_cfg: dict, data_dir: Path | str, *, recorder: TrackRecorder | None = None):
        sensing = room_cfg.get("sensing") or {}
        self.nodes = node_positions(room_cfg)
        self.smoother = Smoother(float(sensing.get("track_smooth_s", 1.0)))
        self.gate_sum = float(sensing.get("zone_gate_sum", 8.0))     # same motion gate as the zone classifier
        self.recorder = recorder or TrackRecorder(data_dir)

    def tick(self, now: float, fragment: dict) -> dict | None:
        """The smoothed dot for the state snapshot ({"pos": [x, y], "spread": s}) or None."""
        frame = None
        if fragment.get("sensing") in ("ok", "replay"):
            link_z = {k: (v or {}).get("z") for k, v in (fragment.get("links") or {}).items()}
            motion = sum(min(Z_CAP, max(0.0, float(z))) for z in link_z.values() if z is not None)
            if motion >= self.gate_sum:
                frame = centre(link_z, self.nodes)
        pos = self.smoother.update(now, frame)
        if pos is None:
            return None
        zones = fragment.get("zones") or {}
        zone = next((z for z, v in zones.items() if (v or {}).get("occupied")), None)
        self.recorder.append(now, pos[0], pos[1], zone)
        return {"pos": [round(pos[0], 3), round(pos[1], 3)], "spread": round(frame[3], 3)}

    def points(self, t0: float, t1: float) -> list[dict]:
        return self.recorder.points(t0, t1)

    def flush(self) -> None:
        self.recorder.flush()
