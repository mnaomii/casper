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
    for k in range(3):
        tr.add(0, 1, 0.01 * k, amps, -40)
    assert tr.scores(0.05)["0-1"] is None


def _stream(rate_hz, secs, seed=3, tr=None):
    tr = tr or CsiLinkTracker(LINKS)
    r = np.random.default_rng(seed)
    base = 60 + 20 * np.sin(np.arange(52))
    n = int(rate_hz * secs)
    t = 0.0
    for _ in range(n):
        tr.add(0, 1, t, base * (1 + 0.03 * r.standard_normal(52)), -40)
        t += 1.0 / rate_hz
    return tr, t - 1.0 / rate_hz


@pytest.mark.parametrize("rate", [2, 4, 7])
def test_slow_streams_get_scores(rate):
    tr, end = _stream(rate, 8.0)
    s = tr.scores(end)["0-1"]
    assert s is not None and 0.01 <= s <= 0.06


def test_fast_stream_unchanged():
    # 50 Hz: score equals the plain 1 s window std, whatever max_window_s is
    a, end = _stream(50, 4.0)
    b, _ = _stream(50, 4.0, tr=CsiLinkTracker(LINKS, max_window_s=1.0))
    assert a.scores(end)["0-1"] == pytest.approx(b.scores(end)["0-1"])
    assert len(a._streams[(0, 1)].window) > 0
    lo = end - 1.0
    ref = np.vstack([x for t, x in a._streams[(0, 1)].window if t >= lo])
    assert a.scores(end)["0-1"] == pytest.approx(float(np.std(ref, axis=0).mean()))


def test_half_hz_stream_stays_none():
    tr, end = _stream(0.5, 12.0)
    assert tr.scores(end)["0-1"] is None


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
