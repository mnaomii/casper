"""Calibration maths: baselines, z-scores, link hysteresis (cards A3.2a, A3.2b).

Part 1 (A3.2a): robust baseline (median, 1.4826 * MAD), z-score with an
epsilon floor, and a per-link on/off state machine with time hysteresis.
Time always comes from the caller.

Part 2 (A3.2b): ``EmptyCalibrator`` collects scores during an empty-room
window; ``CalibrationStore`` keeps baselines and zone templates and persists
them atomically to ``data/calibration.json``.
"""

from __future__ import annotations

import json
import os
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path

_TOL = 1e-9


def robust_baseline(samples: list[float]) -> tuple[float, float]:
    """Return ``(median, 1.4826 * MAD)`` of ``samples``."""
    vals = [float(x) for x in samples]
    if not vals:
        raise ValueError("robust_baseline needs at least one sample")
    med = statistics.median(vals)
    mad = statistics.median(abs(x - med) for x in vals)
    return float(med), 1.4826 * float(mad)


def zscore(score: float, b: float, s: float, eps: float = 0.001) -> float:
    """``(score - b) / max(s, eps)``; may be negative."""
    return (score - b) / max(s, eps)


class LinkHysteresis:
    """Active when ``z > z_on`` for ``on_s``; inactive when ``z < z_off`` for ``off_s``."""

    def __init__(self, z_on: float = 5.0, z_off: float = 3.0, on_s: float = 0.3, off_s: float = 1.5):
        self.z_on = float(z_on)
        self.z_off = float(z_off)
        self.on_s = float(on_s)
        self.off_s = float(off_s)
        self.active: bool = False
        self._above_since: float | None = None
        self._below_since: float | None = None

    def update(self, z: float | None, now: float) -> bool:
        if z is None:
            self._above_since = None
            self._below_since = None
            return self.active
        if not self.active:
            if z > self.z_on:
                if self._above_since is None:
                    self._above_since = now
                if now - self._above_since >= self.on_s - _TOL:
                    self.active = True
                    self._above_since = None
                    self._below_since = None
            else:
                self._above_since = None
        else:
            if z < self.z_off:
                if self._below_since is None:
                    self._below_since = now
                if now - self._below_since >= self.off_s - _TOL:
                    self.active = False
                    self._above_since = None
                    self._below_since = None
            else:
                self._below_since = None
        return self.active


class HysteresisBank:
    """One :class:`LinkHysteresis` per link.

    Accepts the ``room.yaml`` ``sensing`` keys (``z_on``, ``z_off``, ``z_on_s``,
    ``z_off_s``) as well as the constructor names (``on_s``, ``off_s``); other
    keys are ignored so the whole ``sensing`` block can be passed in.
    """

    def __init__(self, links: list[str], **cfg):
        params = {
            "z_on": float(cfg.get("z_on", 5.0)),
            "z_off": float(cfg.get("z_off", 3.0)),
            "on_s": float(cfg.get("z_on_s", cfg.get("on_s", 0.3))),
            "off_s": float(cfg.get("z_off_s", cfg.get("off_s", 1.5))),
        }
        self.links = list(links)
        self.by_link: dict[str, LinkHysteresis] = {link: LinkHysteresis(**params) for link in self.links}

    def update(self, zs: dict[str, float | None], now: float) -> dict[str, bool]:
        return {link: h.update(zs.get(link), now) for link, h in self.by_link.items()}


# ---------------------------------------------------------------------------
# Part 2 (A3.2b): empty-room calibration and data/calibration.json
# ---------------------------------------------------------------------------

DEFAULT_LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]


@dataclass
class LinkBaseline:
    b: float
    s: float
    rate_hz: float | None
    rssi: float | None


class CalibrationError(Exception):
    """Raised when some links had too few samples during a calibration window."""

    def __init__(self, missing_links: list[str] | str | None = None, message: str | None = None):
        if isinstance(missing_links, str):          # CalibrationError("calibrate empty room first")
            missing_links, message = [], missing_links
        self.missing_links = list(missing_links or [])
        super().__init__(message or f"not enough data for links: {', '.join(self.missing_links)}")


class EmptyCalibrator:
    """Collects link scores during an empty-room window and turns them into baselines."""

    def __init__(self, links: list[str], seconds: float, *, ticks_per_s: float = 10.0, min_ratio: float = 0.5,
                 optional_links: list[str] | None = None):
        self.links = list(links)
        # links that may stay silent (ext transmitters): they are marked inactive instead of failing finish()
        self.optional_links = [link for link in (optional_links or []) if link in self.links]
        self.inactive_links: list[str] = []
        self.seconds = float(seconds)
        self.ticks_per_s = float(ticks_per_s)
        self.min_ratio = float(min_ratio)
        self.started_at: float | None = None
        self._scores: dict[str, list[float]] = {link: [] for link in self.links}
        self._rates: dict[str, list[float]] = {link: [] for link in self.links}
        self._rssi: dict[str, list[float]] = {link: [] for link in self.links}

    def start(self, now: float) -> None:
        self.started_at = now

    def add(self, now: float, scores: dict[str, float | None], stats: dict[str, dict]) -> None:
        for link in self.links:
            score = scores.get(link)
            if score is not None:
                self._scores[link].append(float(score))
            st = stats.get(link) or {}
            if st.get("rate_hz") is not None:
                self._rates[link].append(float(st["rate_hz"]))
            if st.get("rssi") is not None:
                self._rssi[link].append(float(st["rssi"]))

    def is_done(self, now: float) -> bool:
        return self.started_at is not None and now - self.started_at >= self.seconds - _TOL

    def finish(self) -> dict[str, LinkBaseline]:
        need = self.min_ratio * self.seconds * self.ticks_per_s
        short = [link for link in self.links if len(self._scores[link]) < need]
        missing = [link for link in short if link not in self.optional_links]
        if missing:
            raise CalibrationError(missing)
        self.inactive_links = short
        out: dict[str, LinkBaseline] = {}
        for link in self.links:
            if link in short:
                continue
            b, s = robust_baseline(self._scores[link])
            rate = float(statistics.median(self._rates[link])) if self._rates[link] else None
            rssi = float(statistics.median(self._rssi[link])) if self._rssi[link] else None
            out[link] = LinkBaseline(b=b, s=s, rate_hz=rate, rssi=rssi)
        return out


class CalibrationStore:
    """Baselines + zone templates, persisted as JSON (schema version 1)."""

    VERSION = 1

    def __init__(self, path: str | Path = "data/calibration.json", *, links: list[str] | None = None):
        self.path = Path(path)
        self.links = list(links) if links else list(DEFAULT_LINKS)
        self.empty_at: float | None = None
        self.seconds: float | None = None
        self.baselines: dict[str, LinkBaseline] = {}
        self.inactive_links: list[str] = []      # optional links that had no usable scores at calibration
        self.zone_templates: dict[str, list[float]] = {}
        self.zone_meta: dict[str, dict] = {}

    def is_calibrated(self) -> bool:
        return bool(self.links) and all(link in self.baselines for link in self.links if link not in self.inactive_links)

    def set_empty(self, baselines: dict[str, LinkBaseline], now: float, seconds: float,
                  inactive_links: list[str] | None = None) -> None:
        self.baselines = dict(baselines)     # zone templates are kept
        self.inactive_links = list(inactive_links or [])
        self.empty_at = float(now)
        self.seconds = seconds

    def set_zone_template(self, zone: str, vec: list[float], now: float, seconds: float) -> None:
        self.zone_templates[zone] = [float(x) for x in vec]
        self.zone_meta[zone] = {"at": float(now), "seconds": seconds}

    def z(self, link: str, score: float | None, eps: float = 0.001) -> float | None:
        bl = self.baselines.get(link)
        if bl is None or score is None:
            return None
        return zscore(score, bl.b, bl.s, eps)

    def to_dict(self) -> dict:
        return {
            "version": self.VERSION,
            "empty_at": self.empty_at,
            "seconds": self.seconds,
            "inactive_links": list(self.inactive_links),
            "links": {link: asdict(bl) for link, bl in self.baselines.items()},
            "zones": {zone: {"template": list(vec), **self.zone_meta.get(zone, {})}
                      for zone, vec in self.zone_templates.items()},
        }

    def load(self) -> bool:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != self.VERSION:
                return False
            baselines = {
                str(link): LinkBaseline(
                    b=float(v["b"]), s=float(v["s"]),
                    rate_hz=None if v.get("rate_hz") is None else float(v["rate_hz"]),
                    rssi=None if v.get("rssi") is None else float(v["rssi"]),
                )
                for link, v in (data.get("links") or {}).items()
            }
            templates, meta = {}, {}
            for zone, v in (data.get("zones") or {}).items():
                templates[str(zone)] = [float(x) for x in v["template"]]
                meta[str(zone)] = {"at": v.get("at"), "seconds": v.get("seconds")}
            empty_at = data.get("empty_at")
            empty_at = None if empty_at is None else float(empty_at)
            inactive = [str(x) for x in (data.get("inactive_links") or [])]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return False
        self.baselines = baselines
        self.inactive_links = inactive
        self.zone_templates = templates
        self.zone_meta = meta
        self.empty_at = empty_at
        self.seconds = data.get("seconds")
        return True

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
