"""Odd-behaviour anomaly score for CSI windows (card ML8, #379). Numpy only.

The model is trained on **normal** windows only (empty room, authorised people doing normal
things) by ``tools/ml/train_anomaly.py`` and flags windows that look like nothing seen there
(a board wrapped in foil, a tailgate, ...). It takes the raw feature vector of
``bvl.sensing.ml.features.CsiWindowFeatures.vector`` and:

1. scales every feature robustly (median / IQR of the normal training windows) and compresses the
   tails (``sign(z) * log1p(|z|)``), so one huge feature can't swamp the rest;
2. projects onto the top principal components of the normal windows;
3. scores ``0.5 * residual / median_residual + 0.5 * mahalanobis / median_mahalanobis``: the
   reconstruction error outside the PCA subspace plus a shrinkage Mahalanobis distance inside it,
   each normalised by its median on the training windows (so a typical normal window scores ~1);
4. calibrates ``p`` = fraction of held-out normal windows (leave-one-session-out) scoring strictly below;
   ``odd`` = ``p`` above the threshold picked for the target false-alarm rate.

Input (``meta["input"]``): ``empty_z`` (default of ``train_anomaly.py``) = the feature vector as robust z-scores
against an empty-room recording (``EmptyBaseline``, as in ML2 / ML5), so slow drift of RSSI, gain or rate
between the training evening and the demo is measured against *today's* empty room. The training baseline is
stored in ``meta["baseline"]``; live, the baseline refitted at the last empty-room calibration is passed to
``score`` instead. ``raw`` (older models) = the raw vector.

The stored ``k`` / ``n`` say how the threshold was tuned: an alarm needs ``k`` odd windows among
the last ``n`` (see ``Persistence``). Nothing loads the model unless asked, so the engine's default
behaviour is unchanged.

File (``data/ml/anomaly_model.npz``, ``allow_pickle=False``): arrays ``center``, ``scale``,
``mean``, ``components`` (k x d), ``inv_var`` (k), ``res_med``, ``maha_med``, ``calib`` (sorted
held-out normal scores) and ``meta`` (JSON: feature_names, method, threshold, k, n, trained_at,
sessions, ...).
"""

from __future__ import annotations

import collections
import json
import logging
from pathlib import Path

import numpy as np

from bvl.sensing.ml.features import EmptyBaseline

log = logging.getLogger(__name__)

METHOD = "pca_maha"
ARRAYS = ("center", "scale", "mean", "components", "inv_var", "res_med", "maha_med", "calib")
_EPS = 1e-6


def robust_scale(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-feature median and spread (IQR / 1.349; std, then 1 when that is 0 too)."""
    X = np.asarray(X, dtype=np.float64)
    center = np.median(X, axis=0)
    q75, q25 = np.percentile(X, [75, 25], axis=0)
    scale = (q75 - q25) / 1.349
    std = X.std(axis=0)
    scale = np.where(scale > _EPS, scale, np.where(std > _EPS, std, 1.0))
    return center, scale


def _squash(z: np.ndarray) -> np.ndarray:
    return np.sign(z) * np.log1p(np.abs(z))


def _parts(params: dict, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``(residual, mahalanobis)`` per row, both mean squares (per dimension)."""
    Z = _squash(np.nan_to_num((np.atleast_2d(X) - params["center"]) / params["scale"]))
    D = Z - params["mean"]
    P = D @ params["components"].T
    res = np.maximum((D * D).sum(axis=1) - (P * P).sum(axis=1), 0.0)
    n_res = max(D.shape[1] - P.shape[1], 1)
    maha = (P * P * params["inv_var"]).sum(axis=1)
    return res / n_res, maha / max(P.shape[1], 1)


def fit_params(X: np.ndarray, *, var_keep: float = 0.95, max_k: int = 20, shrink: float = 0.1) -> dict:
    """Fit scaling + PCA + shrinkage covariance on normal windows ``X`` (raw features)."""
    X = np.asarray(X, dtype=np.float64)
    if X.ndim != 2 or len(X) < 3:
        raise ValueError("need at least 3 normal windows to fit")
    center, scale = robust_scale(X)
    Z = _squash((X - center) / scale)
    mean = Z.mean(axis=0)
    D = Z - mean
    _, s, vt = np.linalg.svd(D, full_matrices=False)
    var = s ** 2 / max(len(D) - 1, 1)
    total = float(var.sum())
    if total <= _EPS:
        k = 1
    else:
        k = int(np.searchsorted(np.cumsum(var) / total, var_keep) + 1)
    k = int(np.clip(k, 1, max(1, min(max_k, X.shape[1] - 1, len(X) - 1))))
    lam = var[:k]
    lam = (1.0 - shrink) * lam + shrink * float(lam.mean()) + _EPS
    params = {"center": center, "scale": scale, "mean": mean, "components": vt[:k].copy(),
              "inv_var": 1.0 / lam, "res_med": np.ones(1), "maha_med": np.ones(1)}
    res, maha = _parts(params, X)
    params["res_med"] = np.array([max(float(np.median(res)), _EPS)])
    params["maha_med"] = np.array([max(float(np.median(maha)), _EPS)])
    return params


def score_params(params: dict, X: np.ndarray) -> np.ndarray:
    """Raw anomaly score per row of ``X`` (~1 for a typical normal window)."""
    res, maha = _parts(params, X)
    return 0.5 * res / float(params["res_med"][0]) + 0.5 * maha / float(params["maha_med"][0])


def calib_p(calib: np.ndarray, scores) -> np.ndarray:
    """``p`` = fraction of the sorted calibration scores strictly below each score: the highest held-out
    normal window gets ``(N-1)/N``, only a score above all of them reaches 1."""
    return np.searchsorted(calib, np.asarray(scores, dtype=np.float64), side="left") / len(calib)


class Persistence:
    """``k`` of the last ``n`` windows odd -> alarm. Feed one ``odd`` flag per window."""

    def __init__(self, k: int = 3, n: int = 5):
        self.k, self.n = int(k), int(n)
        self._buf: collections.deque = collections.deque(maxlen=self.n)

    def update(self, odd: bool) -> bool:
        self._buf.append(bool(odd))
        return sum(self._buf) >= self.k

    def reset(self) -> None:
        self._buf.clear()


class AnomalyModel:
    def __init__(self, params: dict, meta: dict):
        self.params = {k: np.asarray(params[k], dtype=np.float64) for k in ARRAYS}
        self.meta = dict(meta)
        self.feature_names = list(self.meta["feature_names"])
        self.threshold = float(self.meta["threshold"])
        self.k = int(self.meta.get("k", 1))
        self.n = int(self.meta.get("n", 1))
        self.input = str(self.meta.get("input", "raw"))
        self.baseline: EmptyBaseline | None = None
        if self.meta.get("baseline"):
            self.baseline = EmptyBaseline.from_dict(self.meta["baseline"])
        self._calib = np.sort(self.params["calib"])

    def prepare(self, x, baseline: EmptyBaseline | None = None) -> np.ndarray:
        """Raw feature vector(s) -> the model's input (empty-room z-scores for ``empty_z`` models)."""
        x = np.asarray(x, dtype=np.float64)
        if self.input != "empty_z":
            return x
        b = baseline if baseline is not None else self.baseline
        return b.transform(x)

    # ------------------------------------------------------------------ scoring
    def p_of(self, scores) -> np.ndarray:
        """Fraction of held-out normal windows scoring below ``scores``."""
        return calib_p(self._calib, scores)

    def score_batch(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        s = score_params(self.params, X)
        p = self.p_of(s)
        return s, p, p > self.threshold

    def score(self, x: np.ndarray, baseline: EmptyBaseline | None = None) -> dict:
        """One raw feature vector -> ``{"score", "p", "odd"}``. ``baseline``: today's empty room (``empty_z``
        models; default the training one)."""
        x = self.prepare(np.asarray(x, dtype=np.float64).reshape(1, -1), baseline)
        s = float(score_params(self.params, x)[0])
        p = int(np.searchsorted(self._calib, s, side="left")) / len(self._calib)
        return {"score": s, "p": p, "odd": bool(p > self.threshold)}

    def persistence(self) -> Persistence:
        return Persistence(self.k, self.n)

    # ------------------------------------------------------------------ io
    def save(self, path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            np.savez_compressed(fh, meta=np.array(json.dumps(self.meta)), **self.params)

    @classmethod
    def load(cls, path, feature_names: list[str] | None = None) -> "AnomalyModel | None":
        """The model at ``path``, or None (one log line) if it is missing, invalid or built for other features."""
        path = Path(path)
        if not path.exists():
            log.info("anomaly model %s not found; anomaly score off", path)
            return None
        try:
            with np.load(path, allow_pickle=False) as z:
                meta = json.loads(str(z["meta"]))
                params = {k: np.array(z[k], dtype=np.float64) for k in ARRAYS}
            model = cls(params, meta)
            d = len(model.feature_names)
            p = model.params
            ok = (p["center"].shape == p["scale"].shape == p["mean"].shape == (d,)
                  and p["components"].ndim == 2 and p["components"].shape[1] == d
                  and p["inv_var"].shape == (p["components"].shape[0],) and len(p["calib"]) > 0
                  and all(np.isfinite(v).all() for v in p.values()))
            if not ok:
                raise ValueError("array shapes don't match feature_names")
            if model.input not in ("raw", "empty_z"):
                raise ValueError(f"unknown input {model.input!r}")
            if model.input == "empty_z" and (model.baseline is None or model.baseline.names != model.feature_names):
                raise ValueError("empty_z model without a matching baseline")
        except Exception as e:  # noqa: BLE001 - any bad file means "no model"
            log.warning("anomaly model %s invalid (%s); anomaly score off", path, e)
            return None
        if feature_names is not None and list(feature_names) != model.feature_names:
            log.warning("anomaly model %s was built for other features; anomaly score off", path)
            return None
        return model
