"""Odd-behaviour anomaly score, runtime side (card ML8, #379)."""

import json
import time

import numpy as np
import pytest

from bvl.sensing.ml.anomaly import AnomalyModel, Persistence, calib_p, fit_params, score_params
from bvl.sensing.ml.features import feature_names

LINKS = ["0-1", "2-3", "0-3", "0-2", "1-3"]
NAMES = feature_names(LINKS)
D = len(NAMES)


def normal_data(n=600, seed=0):
    mix = np.random.default_rng(99).normal(size=(4, D))     # the same "room" for every seed
    rng = np.random.default_rng(seed)
    latent = rng.normal(size=(n, 4))
    return 5.0 + latent @ mix + 0.1 * rng.normal(size=(n, D))


@pytest.fixture(scope="module")
def model():
    X = normal_data()
    params = fit_params(X[:400])
    params["calib"] = np.sort(score_params(params, X[400:]))
    meta = {"feature_names": NAMES, "method": "pca_maha", "threshold": 0.99, "k": 3, "n": 5,
            "trained_at": "2026-12-05T22:00:00", "sessions": ["a", "b"]}
    return AnomalyModel(params, meta)


def test_score_dict_and_normal_vs_odd(model):
    X = normal_data(seed=1)
    out = model.score(X[0])
    assert set(out) == {"score", "p", "odd"}
    assert isinstance(out["score"], float) and isinstance(out["odd"], bool)
    assert 0.0 <= out["p"] <= 1.0
    s, p, odd = model.score_batch(X)
    assert np.median(s) < 3.0
    assert odd.mean() < 0.05
    weird = X[0].copy()
    weird[:11] = 0.0                      # one link's features collapse (foil-like)
    w = model.score(weird)
    assert w["odd"] and w["p"] == 1.0 and w["score"] > s.max()


def test_p_is_fraction_strictly_below():
    calib = np.array([1.0, 2.0, 3.0, 4.0])
    assert list(calib_p(calib, [0.5, 1.0, 2.5, 4.0, 9.0])) == [0.0, 0.0, 0.5, 0.75, 1.0]


def test_round_trip(model, tmp_path):
    path = tmp_path / "m.npz"
    model.save(path)
    again = AnomalyModel.load(path, NAMES)
    assert again is not None
    X = normal_data(seed=2)[:20]
    np.testing.assert_allclose(again.score_batch(X)[0], model.score_batch(X)[0])
    assert again.threshold == model.threshold and (again.k, again.n) == (3, 5)
    assert again.meta["sessions"] == ["a", "b"]


def test_load_none_cases(model, tmp_path, caplog):
    assert AnomalyModel.load(tmp_path / "missing.npz") is None
    bad = tmp_path / "bad.npz"
    bad.write_bytes(b"not a zip")
    assert AnomalyModel.load(bad) is None
    path = tmp_path / "m.npz"
    model.save(path)
    assert AnomalyModel.load(path, NAMES[:-1]) is None
    assert AnomalyModel.load(path, list(reversed(NAMES))) is None
    assert AnomalyModel.load(path) is not None
    # arrays that don't fit the names
    wrong = tmp_path / "wrong.npz"
    arrays = {k: v for k, v in model.params.items()}
    arrays["center"] = arrays["center"][:-1]
    np.savez(wrong, meta=np.array(json.dumps(model.meta)), **arrays)
    assert AnomalyModel.load(wrong) is None
    # no meta at all
    nometa = tmp_path / "nometa.npz"
    np.savez(nometa, **model.params)
    assert AnomalyModel.load(nometa) is None


def test_nan_input_does_not_crash(model):
    x = normal_data(seed=3)[0]
    x[5] = np.nan
    out = model.score(x)
    assert np.isfinite(out["score"])


def test_fast_enough(model):
    x = normal_data(seed=4)[0]
    model.score(x)
    n = 500
    t0 = time.perf_counter()
    for _ in range(n):
        model.score(x)
    assert (time.perf_counter() - t0) / n < 1e-3


def test_persistence_k_of_n():
    per = Persistence(3, 5)
    seq = [True, False, True, False, False, True, True, False]
    out = [per.update(x) for x in seq]
    assert out == [False, False, False, False, False, False, True, False]
    per.reset()
    assert per.update(True) is False


def test_fit_needs_data():
    with pytest.raises(ValueError):
        fit_params(np.zeros((2, D)))
