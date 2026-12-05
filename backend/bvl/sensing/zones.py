"""Zone classifier: 6 link z-scores -> one of four zones (cards A3.3a, A3.3b).

The "AI" part, kept simple and explainable (role A §A-3.3):

- feature vector = link z-scores clipped to [0, 20] in ``room.yaml`` link order,
- activity gate: if the sum of positive features is below ``gate_sum`` -> no motion,
- nearest template by cosine similarity; below ``min_similarity`` -> "uncertain",
- a zone must win for ``hold_s`` before it is ``confirmed``.

Default templates come from geometry: the side link next to a zone weighs
1.0, both diagonals 0.6, the other three sides 0.1. A zone in ``room.yaml``
may list its own ``links`` instead (A1.15, for layouts other than the square):
those weigh 1.0 and every other link 0.1. Learned templates (A3.3b) replace
both per zone.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from bvl.sensing.calibration import CalibrationError

ZONES =["door", "desk", "workbench", "rack"]
ZONE_SIDE = {"door": "0-3", "desk": "0-1", "workbench": "1-2", "rack": "2-3"}   # contract §9
DIAGONALS = ["0-2", "1-3"]

log = logging.getLogger("bvl.sensing")

_TOL = 1e-9
_Z_CLIP = 20.0


def geometry_templates(links: list[str], zone_links: dict[str, list[str]] | None = None) -> dict[str, np.ndarray]:
    """Per zone a vector in ``links`` order: own side 1.0, diagonals 0.6, other sides 0.1.

    ``zone_links`` (zone -> links, from ``room.yaml``) overrides a zone: its links 1.0, the rest 0.1.
    """
    zone_links = zone_links or {}
    out: dict[str, np.ndarray] = {}
    for zone, side in ZONE_SIDE.items():
        own = zone_links.get(zone)
        if own:
            vec = [1.0 if link in own else 0.1 for link in links]
        else:
            vec = [1.0 if link == side else 0.6 if link in DIAGONALS else 0.1 for link in links]
        out[zone] = np.array(vec, dtype=np.float64)
    return out


def features(z: dict[str, float | None], links: list[str]) -> np.ndarray:
    """Clip z-scores to [0, 20] in ``links`` order; ``None`` counts as 0."""
    vals = [z.get(link) for link in links]
    arr = np.array([0.0 if v is None else float(v) for v in vals], dtype=np.float64)
    return np.clip(arr, 0.0, _Z_CLIP)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


@dataclass
class ZoneResult:
    label: str | None                     # zone id, "uncertain", or None (no motion)
    similarity: float
    scores: dict[str, float] = field(default_factory=dict)
    confirmed: str | None = None


class ZoneClassifier:
    def __init__(self, links: list[str], *, gate_sum: float = 8.0, min_similarity: float = 0.7, hold_s: float = 0.5,
                 zone_links: dict[str, list[str]] | None = None):
        self.links = list(links)
        self.gate_sum = float(gate_sum)
        self.min_similarity = float(min_similarity)
        self.hold_s = float(hold_s)
        zone_links = {z: [str(x) for x in v] for z, v in (zone_links or {}).items() if v}
        for zone, own in zone_links.items():
            missing = [x for x in own if x not in self.links]
            if missing:
                raise ValueError(f"zone {zone} lists links the room does not have: {missing}")
        self.templates: dict[str, np.ndarray] = geometry_templates(self.links, zone_links)
        for zone, side in ZONE_SIDE.items():
            if zone not in zone_links and side not in self.links:      # e.g. the 2-board layout has no 1-2 (A1.14)
                log.warning("zone %s has no side link (%s): run zone calibration", zone, side)
        self.confirmed: str | None = None
        self._cand: str | None = None
        self._cand_since: float | None = None

    def set_template(self, zone: str, vec) -> None:
        arr = np.array(vec, dtype=np.float64).copy()
        if arr.shape != (len(self.links),):
            raise ValueError(f"template for {zone} must have {len(self.links)} values")
        self.templates[zone] = arr

    def classify(self, f: np.ndarray) -> ZoneResult:
        f = np.asarray(f, dtype=np.float64)
        if float(f[f > 0].sum()) < self.gate_sum:
            return ZoneResult(None, 0.0, {zone: 0.0 for zone in self.templates}, None)
        scores = {zone: _cosine(f, tpl) for zone, tpl in self.templates.items()}
        best = max(scores, key=scores.get)
        sim = scores[best]
        label = best if sim >= self.min_similarity else "uncertain"
        return ZoneResult(label, sim, scores, None)

    def update(self, z: dict[str, float | None], now: float, *, ml_zone: str | None = None) -> ZoneResult:
        """``ml_zone`` (ML5, an adopted zone model): a zone or "uncertain" that replaces the template match
        while the activity gate is open; the gate and the ``hold_s`` confirmation stay as they are."""
        res = self.classify(features(z, self.links))
        if ml_zone is not None and res.label is not None:
            res.label = ml_zone
        candidate = res.label if res.label in ZONES else None
        if candidate == self.confirmed:
            self._cand = None
            self._cand_since = None
        else:
            if candidate != self._cand or self._cand_since is None:
                self._cand = candidate
                self._cand_since = now
            if now - self._cand_since >= self.hold_s - _TOL:
                self.confirmed = candidate
                self._cand = None
                self._cand_since = None
        res.confirmed = self.confirmed
        return res


class ZoneCalibrator:
    """Learns a zone template while a person walks inside that zone (A3.3b)."""

    def __init__(self, zone: str, seconds: float, *, gate_sum: float = 8.0, min_samples: int = 20):
        self.zone = zone
        self.seconds = float(seconds)
        self.gate_sum = float(gate_sum)
        self.min_samples = int(min_samples)
        self.started_at: float | None = None
        self._vecs: list[np.ndarray] = []

    def start(self, now: float) -> None:
        self.started_at = now

    def add(self, now: float, f: np.ndarray) -> None:
        f = np.asarray(f, dtype=np.float64)
        if float(f[f > 0].sum()) < self.gate_sum:
            return
        norm = float(np.linalg.norm(f))
        if norm > 0:
            self._vecs.append(f / norm)

    def is_done(self, now: float) -> bool:
        return self.started_at is not None and now - self.started_at >= self.seconds - _TOL

    def finish(self) -> list[float]:
        if len(self._vecs) < self.min_samples:
            raise CalibrationError("not enough motion")
        mean = np.mean(self._vecs, axis=0)
        norm = float(np.linalg.norm(mean))
        if norm == 0:
            raise CalibrationError("not enough motion")
        return [float(x) for x in mean / norm]
