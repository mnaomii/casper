"""Window features for the ML models (card ML2, #368)."""

import math

import numpy as np
import pytest

from bvl.sensing.ml.features import PER_LINK, CsiWindowFeatures, EmptyBaseline, feature_names

LINKS = ["0-1", "2-3", "0-3", "0-2", "1-3"]
N = 52


def col(names, link, feat):
    return names.index(f"{link}:{feat}")


def feed(fx, src, node, t0, seconds, rate, *, depth=0.0, freq=1.0, seed=0, noise=0.002, rssi=-50):
    rng = np.random.default_rng(seed)
    base = 50.0 + 20.0 * np.sin(0.3 * np.arange(N))
    for k in range(int(seconds * rate)):
        t = t0 + k / rate
        amps = base * (1.0 + depth * math.sin(2 * math.pi * freq * t) * np.cos(0.2 * np.arange(N)))
        amps = amps * (1.0 + noise * rng.standard_normal(N))
        fx.add(src, node, t, amps, rssi)
    return t0 + seconds


def test_names_and_length():
    fx = CsiWindowFeatures(LINKS)
    assert fx.names == feature_names(LINKS)
    assert len(fx.names) == len(LINKS) * len(PER_LINK)
    assert fx.vector(100.0).shape == (len(fx.names),)


def test_no_packets_means_missing_and_zeros():
    fx = CsiWindowFeatures(LINKS)
    v = fx.vector(100.0)
    for link in LINKS:
        assert v[col(fx.names, link, "missing")] == 1.0
        assert v[col(fx.names, link, "score")] == 0.0


def test_motion_raises_score_and_walk_energy():
    quiet, moving = CsiWindowFeatures(LINKS), CsiWindowFeatures(LINKS)
    end = feed(quiet, 0, 3, 0.0, 12, 35)
    feed(moving, 0, 3, 0.0, 12, 35, depth=0.2, freq=1.0)
    vq, vm = quiet.vector(end), moving.vector(end)
    for feat in ("score", "mad", "iqr", "e_walk"):
        assert vm[col(quiet.names, "0-3", feat)] > 5 * vq[col(quiet.names, "0-3", feat)], feat
    assert vm[col(quiet.names, "0-3", "missing")] == 0.0
    assert vm[col(quiet.names, "0-3", "low_rate")] == 0.0
    assert vm[col(quiet.names, "0-3", "rate_hz")] == pytest.approx(35, abs=1)


def test_breathing_band_vs_walking_band():
    fx = CsiWindowFeatures(LINKS)
    end = feed(fx, 0, 3, 0.0, 12, 35, depth=0.05, freq=0.25)
    v = fx.vector(end)
    assert v[col(fx.names, "0-3", "e_breath")] > 10 * v[col(fx.names, "0-3", "e_walk")]


def test_slow_ext_link_gets_features_not_missing():
    fx = CsiWindowFeatures(LINKS)
    end = feed(fx, 1, 0, 0.0, 12, 2.0, depth=0.2, freq=0.2)      # ext transmitter at 2 Hz
    v = fx.vector(end)
    assert v[col(fx.names, "0-1", "missing")] == 0.0
    assert v[col(fx.names, "0-1", "score")] > 0.0
    assert v[col(fx.names, "0-1", "low_rate")] == 1.0               # too slow for the walking band
    assert v[col(fx.names, "0-1", "e_walk")] == 0.0
    assert v[col(fx.names, "0-1", "rate_hz")] == pytest.approx(2.0, abs=0.6)


def test_too_sparse_is_missing():
    fx = CsiWindowFeatures(LINKS)
    fx.add(1, 0, 10.0, np.full(N, 40.0), -60)
    fx.add(1, 0, 11.0, np.full(N, 40.0), -60)
    assert fx.vector(11.0)[col(fx.names, "0-1", "missing")] == 1.0


def test_gain_jump_is_normalised_away():
    a, b = CsiWindowFeatures(LINKS), CsiWindowFeatures(LINKS)
    base = 50.0 + 20.0 * np.sin(0.3 * np.arange(N))
    for k in range(40):
        t = k / 35
        a.add(0, 3, t, base, -50)
        b.add(0, 3, t, base * (1.4 if k % 2 else 1.0), -50)          # whole-vector gain flips
    i = col(a.names, "0-3", "score")
    assert a.vector(39 / 35)[i] == pytest.approx(b.vector(39 / 35)[i], abs=1e-9)


def test_ignores_unknown_links_and_self_links():
    fx = CsiWindowFeatures(LINKS)
    fx.add(1, 2, 1.0, np.full(N, 40.0), -50)      # 1-2 is not a link in the 2-board layout
    fx.add(3, 3, 1.0, np.full(N, 40.0), -50)
    assert np.all(fx.vector(1.0)[[col(fx.names, link, "missing") for link in LINKS]] == 1.0)


def test_future_packets_are_not_used():
    fx = CsiWindowFeatures(LINKS)
    feed(fx, 0, 3, 0.0, 2, 35)
    feed(fx, 0, 3, 2.0, 2, 35, depth=0.3, seed=1)
    early = CsiWindowFeatures(LINKS)
    feed(early, 0, 3, 0.0, 2, 35)
    i = col(fx.names, "0-3", "score")
    assert fx.vector(1.9)[i] == pytest.approx(early.vector(1.9)[i])


def test_empty_baseline_zscores_and_flags():
    fx = CsiWindowFeatures(LINKS)
    rows = []
    t = 0.0
    for s in range(30):
        t = feed(fx, 0, 3, t, 0.5, 35, seed=s)
        rows.append(fx.vector(t))
    X = np.array(rows)
    bl = EmptyBaseline.fit(fx.names, X)
    Z = bl.transform(X)
    i = col(fx.names, "0-3", "score")
    assert abs(float(np.median(Z[:, i]))) < 0.5
    m = col(fx.names, "0-1", "missing")
    assert np.all(Z[:, m] == 1.0)                                    # flags pass through
    assert np.all(Z[:, col(fx.names, "0-1", "score")] == 0.0)       # missing link -> 0
    moving = CsiWindowFeatures(LINKS)
    end = feed(moving, 0, 3, 0.0, 12, 35, depth=0.2)
    assert bl.transform(moving.vector(end))[i] > 5
    again = EmptyBaseline.from_dict(bl.to_dict())
    assert np.allclose(again.transform(X), Z)
