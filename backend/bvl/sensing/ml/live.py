"""Live presence / zone / count models inside the sensing engine (card ML5, #371).

``config/room.yaml`` ``sensing.ml`` (default ``off`` when the key is missing):

- ``off``: nothing is built; the engine behaves exactly as without ML.
- ``shadow``: the models run on every tick and their output is published (``state.ml``, ``ml_count`` in
  ``door.cross`` / ``zone.enter``) but never changes what the rules see.
- ``auto``: as ``shadow``, and a decision whose model was **adopted** (it beat the rule baseline on held-out
  sessions, ML4) takes part in the engine:
    - zone: the adopted zone model picks the candidate zone instead of the template match (the activity gate,
      the ``hold_s`` confirmation and the "presumed" logic are unchanged);
    - presence: the adopted presence model saying "empty" with ``p >= presence_clear_p`` for
      ``presence_clear_s`` clears a presumed (still) body when no zone has motion.
  Head count is never used by the engine (only published).

Features are ``CsiWindowFeatures`` (same defaults as ``tools/ml/build_dataset.py``) normalised by an
``EmptyBaseline``: fitted live while the engine runs its empty-room calibration (saved next to the model),
else the one stored in the model file. Any error turns ML off for the run (one log line); the rules go on.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np

from bvl.sensing.ml.features import CsiWindowFeatures, EmptyBaseline, feature_names
from bvl.sensing.ml.model import DECISIONS, SensingModel

log = logging.getLogger("bvl.sensing.ml")

MODES = ("off", "shadow", "auto")
DEFAULTS = {
    "mode": "off",
    "model": "data/ml/sensing_model.joblib",
    "baseline": "data/ml/empty_baseline.json",   # live EmptyBaseline from the engine's empty calibration
    "presence_clear_p": 0.8,
    "presence_clear_s": 3.0,
    "zone_min_p": 0.5,                          # below this the ML zone is "uncertain"
    "min_baseline_rows": 20,
}


def ml_config(sensing_cfg: dict | None) -> dict:
    raw = (sensing_cfg or {}).get("ml")
    cfg = dict(DEFAULTS)
    if isinstance(raw, dict):
        cfg.update(raw)
    elif raw is not None:
        cfg["mode"] = raw
    mode = cfg.get("mode")
    cfg["mode"] = "off" if mode in (None, False, "off") else str(mode)
    if cfg["mode"] not in MODES:
        log.warning("sensing.ml %r unknown (off | shadow | auto): ML off", cfg["mode"])
        cfg["mode"] = "off"
    return cfg


class LiveML:
    def __init__(self, links: list[str], cfg: dict, *, root: str | Path = ".", model: SensingModel | None = None):
        self.cfg = cfg
        self.mode: str = cfg["mode"]
        self.links = list(links)
        self.names = feature_names(self.links)
        root = Path(root)
        self.model_path = _resolve(root, cfg["model"])
        self.baseline_path = _resolve(root, cfg["baseline"])
        self.model = model if model is not None else SensingModel.load(self.model_path, self.names)
        self.fx = CsiWindowFeatures(self.links) if self.model is not None else None
        self.baseline: EmptyBaseline | None = None
        self.baseline_source: str | None = None
        self._load_baseline()
        self.failed: str | None = None
        self.pred: dict = {d: None for d in DECISIONS}
        self.infer_ms: float | None = None
        self._cal_rows: list[np.ndarray] | None = None
        self._empty_since: float | None = None

    # ------------------------------------------------------------------ setup
    def _load_baseline(self) -> None:
        if self.model is None:
            return
        try:
            if self.baseline_path.exists():
                d = json.loads(self.baseline_path.read_text(encoding="utf-8"))
                if list(d.get("names", [])) == self.names:
                    self.baseline, self.baseline_source = EmptyBaseline.from_dict(d), "live"
                    return
                log.warning("ML empty baseline %s is for other links: using the model's", self.baseline_path)
        except Exception as e:  # noqa: BLE001
            log.warning("ML empty baseline %s not loaded (%s): using the model's", self.baseline_path, e)
        if self.model.baseline and list(self.model.baseline.get("names", [])) == self.names:
            self.baseline, self.baseline_source = EmptyBaseline.from_dict(self.model.baseline), "model"

    @property
    def active(self) -> bool:
        return self.model is not None and self.baseline is not None and self.failed is None

    def adopted(self, decision: str) -> bool:
        return self.model is not None and bool(self.model.adopted.get(decision))

    def used(self, decision: str) -> bool:
        """Does this decision change what the engine does? (auto + adopted + running; never the count)."""
        return self.mode == "auto" and decision in ("zone", "presence") and self.adopted(decision) and self.active

    # ------------------------------------------------------------------ input
    def add(self, src: int, node: int, t: float, amps, rssi) -> None:
        if self.fx is None or self.failed is not None:
            return
        try:
            self.fx.add(src, node, t, amps, rssi)
        except Exception as e:  # noqa: BLE001
            self._fail(e)

    # ------------------------------------------------------------------ empty calibration
    def begin_empty_calibration(self) -> None:
        if self.fx is not None:
            self._cal_rows = []

    def abort_empty_calibration(self) -> None:
        self._cal_rows = None

    def finish_empty_calibration(self) -> bool:
        rows, self._cal_rows = self._cal_rows, None
        if not rows or len(rows) < int(self.cfg["min_baseline_rows"]):
            if rows is not None:
                log.warning("ML empty baseline: only %d windows, keeping the %s baseline", len(rows),
                            self.baseline_source)
            return False
        self.baseline, self.baseline_source = EmptyBaseline.fit(self.names, np.vstack(rows)), "live"
        try:
            self.baseline_path.parent.mkdir(parents=True, exist_ok=True)
            self.baseline_path.write_text(json.dumps(self.baseline.to_dict()), encoding="utf-8")
        except OSError:
            log.exception("could not save the ML empty baseline to %s", self.baseline_path)
        return True

    # ------------------------------------------------------------------ tick
    def tick(self, now: float) -> None:
        if self.fx is None or self.failed is not None:
            return
        try:
            t0 = time.perf_counter()
            x = self.fx.vector(now)
            if self._cal_rows is not None:          # the room is empty: collect, don't predict
                self._cal_rows.append(x)
                self.pred = {d: None for d in DECISIONS}
                self._empty_since = None
                return
            if self.baseline is None:
                return
            self.pred = self.model.predict(self.baseline.transform(x))
            self.infer_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            pres = self.pred.get("presence")
            if pres is not None and pres[0] == "empty" and pres[1] >= float(self.cfg["presence_clear_p"]):
                if self._empty_since is None:
                    self._empty_since = now
            else:
                self._empty_since = None
        except Exception as e:  # noqa: BLE001
            self._fail(e)

    def _fail(self, e: Exception) -> None:
        if self.failed is None:
            log.exception("ML sensing failed (%s): rules only from now on", e)
        self.failed = str(e) or type(e).__name__
        self.pred = {d: None for d in DECISIONS}
        self._empty_since = None

    # ------------------------------------------------------------------ what the engine asks
    def zone_label(self) -> str | None:
        """The candidate zone for the classifier when the zone model is used, else None (template decides)."""
        if not self.used("zone") or self.pred.get("zone") is None:
            return None
        label, p = self.pred["zone"]
        return label if p >= float(self.cfg["zone_min_p"]) else "uncertain"

    def room_empty(self, now: float) -> bool:
        """The used presence model has said "empty" confidently for ``presence_clear_s``."""
        return (self.used("presence") and self._empty_since is not None
                and now - self._empty_since >= float(self.cfg["presence_clear_s"]) - 1e-9)

    def count_label(self) -> str | None:
        c = self.pred.get("count") if self.active else None
        return None if c is None else c[0]

    def fragment(self, door_count: int) -> dict:
        out: dict = {"mode": self.mode}
        for d in DECISIONS:
            pr = self.pred.get(d) if self.active else None
            item = {"label": None if pr is None else pr[0], "p": None if pr is None else round(float(pr[1]), 3),
                    "used": self.used(d), "adopted": self.adopted(d)}
            out[d] = item
        cnt = out["count"]["label"]
        out["count_mismatch"] = bool(cnt is not None and cnt != _count_label(door_count))
        out["model_date"] = self.model.trained_at if self.model is not None else None
        out["baseline"] = self.baseline_source
        out["infer_ms"] = self.infer_ms
        out["error"] = self.failed
        return out


def _count_label(n: int) -> str:
    n = int(n or 0)
    return "0" if n <= 0 else "1" if n == 1 else "2+"


def _resolve(root: Path, p) -> Path:
    p = Path(str(p))
    return p if p.is_absolute() else root / p


def build_live_ml(room_cfg: dict, links: list[str], *, root: str | Path = ".") -> LiveML | None:
    """None when ``sensing.ml`` is off; otherwise a ``LiveML`` (without a loadable model it stays idle)."""
    cfg = ml_config((room_cfg or {}).get("sensing"))
    if cfg["mode"] == "off":
        return None
    try:
        return LiveML(links, cfg, root=root)
    except Exception:  # noqa: BLE001 - ML must never stop the engine
        log.exception("ML sensing could not start: rules only")
        return None
