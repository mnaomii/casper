"""Calibration maths: baselines, z-scores, link hysteresis (cards A3.2a, A3.2b).

Part 1 (A3.2a): robust baseline (median, 1.4826 * MAD), z-score with an
epsilon floor, and a per-link on/off state machine with time hysteresis.
Time always comes from the caller.
"""

from __future__ import annotations

import statistics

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
