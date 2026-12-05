"""Room scan (card A1.16a): carry one transmitter (the phone) over a floor grid, record the receivers' mean RSSI
per (spot, receiver) line, and back-project the loss between two scans into a coarse obstacle heatmap.

The image functions are pure (numpy only). ``ScanSession`` is driven by the engine: ``add`` per record, ``tick(now)``.
Time only comes from the caller.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import numpy as np

log = logging.getLogger("bvl.sensing")

SCAN_DEFAULTS = {"mover": 2, "grid_m": 0.75, "settle_s": 4.0, "dwell_s": 5.0, "min_packets": 8,
                 "pixel_m": 0.25, "ellipse_m": 0.15, "alpha": 1.0, "min_db": 3.0}
LABELS = ("reference", "current")


def spot_list(side_m: float, grid_m: float) -> list[dict]:
    """Spots at cell centres in serpentine visit order; label = column letter + row number."""
    n = max(1, round(side_m / grid_m))
    out = []
    for j in range(n):
        for i in (range(n) if j % 2 == 0 else reversed(range(n))):
            out.append({"label": f"{chr(65 + i)}{j + 1}", "x": round((i + 0.5) * grid_m, 3),
                        "y": round((j + 0.5) * grid_m, 3)})
    return out


def _means(scan: dict | None) -> dict:
    if not scan:
        return {}
    return {(s["label"], str(r)): ln["mean"] for s in scan["spots"] for r, ln in s["lines"].items() if ln.get("ok")}


def compute_image(ref: dict | None, cur: dict | None, rx_pos: dict[int, tuple], side_m: float, cfg: dict) -> dict | None:
    """Heatmap from two scans ("diff") or one scan against a path-loss fit ("model"); None below 3 usable lines."""
    pos = {s["label"]: (s["x"], s["y"]) for sc in (ref, cur) if sc for s in sc["spots"]}
    a, b = _means(ref), _means(cur)
    if ref and cur:
        mode, keys = "diff", [k for k in a if k in b]
        delta = np.array([a[k] - b[k] for k in keys])       # positive = more loss now
    else:
        mode, m = "model", a or b
        keys = list(m)
        rxs = sorted({k[1] for k in keys})
        if len(keys) < len(rxs) + 2:      # fewer lines than that and the fit is exact: no residual left to show
            return None
        d = np.array([max(np.hypot(pos[k[0]][0] - rx_pos[int(k[1])][0], pos[k[0]][1] - rx_pos[int(k[1])][1]), 0.1)
                      for k in keys])
        y = np.array([m[k] for k in keys])
        X = np.zeros((len(keys), len(rxs) + 1))
        for row, k in enumerate(keys):
            X[row, rxs.index(k[1])] = 1.0
        X[:, -1] = -10.0 * np.log10(d)
        beta = np.linalg.lstsq(X, y, rcond=None)[0]
        delta = X @ beta - y
    if len(keys) < 3:
        return None
    pa = np.array([pos[k[0]] for k in keys])
    pb = np.array([rx_pos[int(k[1])] for k in keys])
    dk = np.maximum(np.linalg.norm(pa - pb, axis=1), 0.1)
    pix = float(cfg["pixel_m"])
    n = round(side_m / pix)
    max_db = round(float(delta.max()), 3)       # largest single-line loss in dB: the honest "is anything there" number
    if max_db < float(cfg.get("min_db", 3.0)):
        return {"mode": mode, "nx": n, "ny": n, "pixel_m": pix, "values": [0.0] * (n * n), "peak": None,
                "max_db": max_db, "lines": len(keys)}
    c = (np.arange(n) + 0.5) * pix
    P = np.array([(x, y) for y in c for x in c])             # row-major, row 0 = y top (door side)
    via = (np.linalg.norm(P[None] - pa[:, None], axis=2) + np.linalg.norm(P[None] - pb[:, None], axis=2))
    W = np.where(via < dk[:, None] + float(cfg["ellipse_m"]), 1.0 / np.sqrt(dk)[:, None], 0.0)
    x = np.linalg.solve(W.T @ W + float(cfg["alpha"]) * np.eye(n * n), W.T @ delta)
    x = np.clip(x, 0.0, None)
    mx = float(x.max())
    peak = P[int(np.argmax(x))]
    return {"mode": mode, "nx": n, "ny": n, "pixel_m": pix,
            "values": [round(float(v), 3) for v in (x / mx if mx > 0 else np.zeros_like(x))],
            "peak": {"x": round(float(peak[0]), 3), "y": round(float(peak[1]), 3)},
            "max_db": max_db, "lines": len(keys)}


class ScanSession:
    def __init__(self, cfg: dict, side_m: float, rx_pos: dict[int, tuple], scan_dir: str | Path):
        self.cfg = {**SCAN_DEFAULTS, **cfg}
        self.side_m, self.rx_pos, self.dir = float(side_m), rx_pos, Path(scan_dir)
        self.spots = spot_list(self.side_m, float(self.cfg["grid_m"]))
        self.scans: dict[str, dict] = {}
        self.image: dict | None = None
        self.last_spots: list[dict] = []
        self.active, self.label = False, None
        self._reset_run()
        self.load()

    def _reset_run(self) -> None:
        self.idx, self.phase, self._t0, self._now = 0, None, None, None
        self._rssi: dict[int, list[float]] = {}
        self._done: list[dict] = []

    # ------------------------------------------------------------------ persistence
    def load(self) -> None:
        for label in LABELS:
            try:
                scan = json.loads((self.dir / f"{label}.json").read_text(encoding="utf-8"))
                _means(scan)
                spots = [{k: s[k] for k in ("label", "x", "y", "ok")} for s in scan["spots"]]
            except FileNotFoundError:
                continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                log.warning("ignoring unreadable scan file %s", self.dir / f"{label}.json")
                continue
            self.scans[label], self.last_spots = scan, spots
        self._recompute()

    def _recompute(self) -> None:
        try:
            self.image = compute_image(self.scans.get("reference"), self.scans.get("current"), self.rx_pos,
                                       self.side_m, self.cfg)
        except (KeyError, ValueError, np.linalg.LinAlgError):
            log.exception("scan image failed")
            self.image = None

    def _save(self, scan: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{scan['label']}.json"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(scan, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    # ------------------------------------------------------------------ run
    def begin(self, label: str) -> None:
        if label not in LABELS:
            raise ValueError(f"unknown scan label {label!r}; expected one of {LABELS}")
        if self.active:
            raise RuntimeError("scan already running")
        self._reset_run()
        self.active, self.label, self.phase = True, label, "settle"

    def stop(self) -> None:
        self.active, self.label = False, None
        self._reset_run()

    def add(self, src: int, node: int, rssi: float) -> None:
        if self.active and self.phase == "capture" and src == int(self.cfg["mover"]) and node in self.rx_pos:
            self._rssi.setdefault(node, []).append(float(rssi))

    def tick(self, now: float) -> bool:
        """Advance the phases; True on the tick that finishes the last spot."""
        if not self.active:
            return False
        self._now = now
        if self._t0 is None:
            self._t0 = now
        if now - self._t0 < self._dur():
            return False
        self._t0 = now
        if self.phase == "settle":
            self.phase = "capture"
            return False
        self._finish_spot()
        if self.idx < len(self.spots):
            self.phase = "settle"
            return False
        scan = {"label": self.label, "spots": self._done}
        try:
            self._save(scan)
        except OSError:
            log.exception("could not save scan to %s", self.dir)
        self.scans[self.label] = scan
        self.last_spots = [{k: s[k] for k in ("label", "x", "y", "ok")} for s in self._done]
        self._recompute()
        self.stop()
        return True

    def _dur(self) -> float:
        return float(self.cfg["settle_s" if self.phase == "settle" else "dwell_s"])

    def _finish_spot(self) -> None:
        lines = {}
        for r in sorted(self.rx_pos):
            v = self._rssi.get(r, [])
            ok = len(v) >= int(self.cfg["min_packets"])
            lines[str(r)] = ({"ok": True, "mean": round(float(np.mean(v)), 3), "std": round(float(np.std(v)), 3),
                              "n": len(v)} if ok else {"ok": False, "n": len(v)})
        self._done.append({**self.spots[self.idx], "ok": any(ln["ok"] for ln in lines.values()), "lines": lines})
        self.idx += 1
        self._rssi = {}

    # ------------------------------------------------------------------ output
    def fragment(self) -> dict:
        spot = remaining = None
        if self.active:
            s = self.spots[min(self.idx, len(self.spots) - 1)]
            spot = {"i": self.idx, "label": s["label"], "x": s["x"], "y": s["y"]}
            elapsed = 0.0 if self._t0 is None or self._now is None else self._now - self._t0
            remaining = round(max(0.0, self._dur() - elapsed), 3)
            spots = [{"label": s["label"], "x": s["x"], "y": s["y"], "ok": s["ok"]} for s in self._done] + [
                {**p, "ok": None} for p in self.spots[self.idx:]]
        else:
            spots = self.last_spots
        return {"active": self.active, "label": self.label, "phase": self.phase if self.active else None,
                "spot": spot, "remaining_s": remaining, "done": self.idx, "total": len(self.spots), "spots": spots,
                "has_reference": "reference" in self.scans, "has_current": "current" in self.scans,
                "image": self.image}
