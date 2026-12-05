import time

import numpy as np
import pytest

from bvl.ingest.csi_decode import decode_csi
from bvl.ingest.parser import CsiRecord, parse_line
from bvl.sensing.csi import CsiLinkTracker, link_id
from bvl.sensing.synth import LINKS, Segment, synth_lines


def feed(tracker, timed_lines, scale=None):
    rng = np.random.default_rng(42)
    last = None
    for t, line in timed_lines:
        rec = parse_line(line)
        if not isinstance(rec, CsiRecord):
            continue
        amps = decode_csi(rec.hex, rec.first_word_invalid)
        if scale:
            amps = amps * rng.uniform(0.5, 2.0)
        tracker.add(rec.src, rec.node, t, amps, rec.rssi)
        last = t
    return last


def test_quiet_scores():
    tr = CsiLinkTracker(LINKS)
    t0 = time.perf_counter()
    end = feed(tr, synth_lines([], 3.0, seed=0))
    elapsed = time.perf_counter() - t0
    print(f"12 streams x 150 packets in {elapsed:.2f} s")
    assert elapsed < 10
    for link, s in tr.scores(end).items():
        assert 0.005 <= s <= 0.02, (link, s)


def test_desk_scores():
    tr = CsiLinkTracker(LINKS)
    end = feed(tr, synth_lines([Segment(0, 3, "desk")], 3.0, seed=0))
    s = tr.scores(end)
    assert 0.07 <= s["0-1"] <= 0.20
    assert 0.04 <= s["0-2"] <= 0.12
    assert 0.04 <= s["1-3"] <= 0.12
    for link in ("1-2", "2-3", "0-3"):
        assert 0.005 <= s[link] <= 0.02, (link, s[link])


def test_agc_invariance():
    lines = synth_lines([], 3.0, seed=0)
    a, b = CsiLinkTracker(LINKS), CsiLinkTracker(LINKS)
    end = feed(a, lines)
    feed(b, lines, scale=True)
    sa, sb = a.scores(end), b.scores(end)
    for link in LINKS:
        assert abs(sa[link] - sb[link]) / sa[link] < 0.15


def test_link_stats():
    tr = CsiLinkTracker(LINKS)
    end = feed(tr, synth_lines([], 3.0, seed=0))
    stats = tr.link_stats(end)
    for link in LINKS:
        assert 45 <= stats[link]["rate_hz"] <= 55
        assert -50 <= stats[link]["rssi"] <= -38
    assert 135 <= tr.node_rx_rate(0, end) <= 165


def test_too_few_packets():
    tr = CsiLinkTracker(LINKS)
    amps = np.full(52, 50.0)
    for k in range(5):
        tr.add(0, 1, 0.01 * k, amps, -40)
    assert tr.scores(0.05)["0-1"] is None


def test_hampel_reduces_spike():
    rng = np.random.default_rng(1)
    base = 60 + 20 * np.sin(np.arange(52))

    def run(hampel):
        tr = CsiLinkTracker(LINKS, hampel=hampel)
        r = np.random.default_rng(1)
        t = 0.0
        for _ in range(60):
            tr.add(0, 1, t, base * (1 + 0.01 * r.standard_normal(52)), -40)
            t += 0.02
        spike = base * (1 + 0.01 * r.standard_normal(52))
        spike[10] *= 5
        tr.add(0, 1, t, spike, -40)
        return tr.scores(t)["0-1"]

    del rng
    assert run(True) < run(False)


def test_link_id():
    assert link_id(3, 0) == "0-3"
    assert link_id(1, 2) == "1-2"


def test_last_amps():
    tr = CsiLinkTracker(LINKS)
    feed(tr, synth_lines([], 0.5, seed=0))
    a = tr.last_amps("0-1")
    assert a.shape == (52,)
    assert a.mean() == pytest.approx(1.0, abs=1e-6)
    assert tr.last_amps("9-9") is None


def test_ignored_packets():
    tr = CsiLinkTracker(LINKS)
    amps = np.full(52, 50.0)
    tr.add(-1, 1, 0.0, amps, -40)
    tr.add(1, 1, 0.0, amps, -40)
    tr.add(0, 1, 0.0, np.zeros(52), -40)
    assert tr.node_rx_rate(1, 0.0) == 0.0
