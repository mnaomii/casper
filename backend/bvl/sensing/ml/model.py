"""Presence / zone / count models: load and predict (card ML4, #370; used live by ML5, #371).

The model file (``data/ml/sensing_model.joblib``, written by ``tools/ml/train.py``) holds one small
scikit-learn ``MLPClassifier`` per decision, trained on the window features of ``features.py`` after the
empty-room z-scores (``EmptyBaseline``), plus the adoption flags: a decision is ``adopted`` only if its
held-out macro-F1 beat the rule baseline by at least 5 points (ML3, #369).

Inputs go through a fixed squashing ``sign(x) * log1p(|x|)`` (z-scores clipped to +-50) instead of a fitted
scaler, so pretraining on simulated data and fine-tuning on real data see the same input scale.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("bvl.sensing.ml")

DECISIONS = ("presence", "zone", "count")
CLASSES = {
    "presence": ["empty", "occupied"],
    "zone": ["door", "desk", "workbench", "rack"],
    "count": ["0", "1", "2+"],
}
FORMAT_VERSION = 1
_CLIP = 50.0


def squash(X) -> np.ndarray:
    X = np.clip(np.asarray(X, dtype=np.float64), -_CLIP, _CLIP)
    return np.sign(X) * np.log1p(np.abs(X))


class SensingModel:
    def __init__(self, bundle: dict):
        self.bundle = bundle
        self.feature_names: list[str] = list(bundle["feature_names"])
        self.models: dict = dict(bundle["models"])
        self.adopted: dict[str, bool] = {d: bool(bundle.get("adopted", {}).get(d, False)) for d in DECISIONS}
        self.scores: dict = dict(bundle.get("scores", {}))
        self.trained_at: str | None = bundle.get("trained_at")
        self.baseline: dict | None = bundle.get("baseline")

    # ------------------------------------------------------------------ io
    @classmethod
    def load(cls, path, feature_names: list[str] | None = None) -> "SensingModel | None":
        """The model, or None (with one log line) if the file is missing, unreadable or for other features."""
        path = Path(path)
        if not path.exists():
            log.info("no ML model at %s: rules only", path)
            return None
        try:
            import joblib

            bundle = joblib.load(path)
        except Exception as e:  # noqa: BLE001 - a bad model file must never stop the engine
            log.warning("ML model %s not loaded (%s): rules only", path, e)
            return None
        if not isinstance(bundle, dict) or bundle.get("version") != FORMAT_VERSION:
            log.warning("ML model %s has an unknown format: rules only", path)
            return None
        if feature_names is not None and list(bundle.get("feature_names", [])) != list(feature_names):
            log.warning("ML model %s was trained on other features (room.yaml links changed?): rules only", path)
            return None
        return cls(bundle)

    def save(self, path) -> Path:
        import joblib

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.bundle, path)
        return path

    # ------------------------------------------------------------------ predict
    def predict(self, x) -> dict[str, tuple[str, float] | None]:
        """``{"presence": (label, p), "zone": (label, p), "count": (label, p)}`` for one feature vector
        (empty-room z-scores, ``feature_names`` order). A decision without a model maps to None."""
        xs = squash(np.asarray(x, dtype=np.float64).reshape(1, -1))
        out: dict[str, tuple[str, float] | None] = {}
        for d in DECISIONS:
            clf = self.models.get(d)
            if clf is None:
                out[d] = None
                continue
            proba = clf.predict_proba(xs)[0]
            i = int(np.argmax(proba))
            out[d] = (CLASSES[d][int(clf.classes_[i])], float(proba[i]))
        return out
