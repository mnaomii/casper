import json
import math

import pytest

from bvl.sensing.calibration import (
    CalibrationError,
    CalibrationStore,
    EmptyCalibrator,
    LinkBaseline,
)
from bvl.sensing.synth import LINKS


def _feed(cal, n, *, start=100.0, none_links=(), every=1):
    for k in range(n):
        now = start + 0.1 * k
        scores = {link: (None if link in none_links or k % every else 0.01 + 0.001 * math.sin(k))
                  for link in LINKS}
        stats = {link: {"rate_hz": 50.0, "rssi": -42.0} for link in LINKS}
        cal.add(now, scores, stats)


def test_finish_baseline():
    cal = EmptyCalibrator(LINKS, 10)
    cal.start(100.0)
    _feed(cal, 100)
    out = cal.finish()
    assert set(out) == set(LINKS)
    for bl in out.values():
        assert abs(bl.b - 0.01) < 0.0005
        assert bl.s > 0
        assert bl.rate_hz == 50.0
        assert bl.rssi == -42.0


def test_missing_link_raises():
    cal = EmptyCalibrator(LINKS, 10)
    cal.start(100.0)
    _feed(cal, 100, none_links=("2-3",))
    with pytest.raises(CalibrationError) as exc:
        cal.finish()
    assert exc.value.missing_links == ["2-3"]


def test_too_few_samples_raises():
    cal = EmptyCalibrator(LINKS, 10)
    cal.start(100.0)
    _feed(cal, 40)
    with pytest.raises(CalibrationError):
        cal.finish()


def test_is_done():
    cal = EmptyCalibrator(LINKS, 10)
    assert not cal.is_done(100.0)
    cal.start(100.0)
    assert not cal.is_done(109.9)
    assert cal.is_done(110.0)


def _store(path):
    st = CalibrationStore(path)
    st.set_empty({link: LinkBaseline(b=0.01, s=0.0004, rate_hz=49.8, rssi=-41.0) for link in LINKS}, 1000.0, 30)
    st.set_zone_template("desk", [0.6, 0.1, 0.1, 0.1, 0.6, 0.6], 1100.0, 20)
    return st


def test_round_trip(tmp_path):
    path = tmp_path / "sub" / "cal.json"
    st = _store(path)
    assert st.is_calibrated()
    st.save()
    other = CalibrationStore(path)
    assert other.load() is True
    assert other.baselines == st.baselines
    assert other.zone_templates == st.zone_templates
    assert other.zone_meta == st.zone_meta
    assert other.empty_at == 1000.0
    assert other.is_calibrated()
    assert not list(path.parent.glob("*.tmp"))


def test_recalibrate_keeps_templates(tmp_path):
    st = _store(tmp_path / "cal.json")
    st.set_empty({link: LinkBaseline(0.02, 0.001, None, None) for link in LINKS}, 2000.0, 30)
    assert "desk" in st.zone_templates


def test_corrupt_and_missing(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert CalibrationStore(bad).load() is False
    assert CalibrationStore(tmp_path / "missing.json").load() is False


def test_z(tmp_path):
    st = _store(tmp_path / "cal.json")
    assert st.z("0-1", 0.05) == pytest.approx((0.05 - 0.01) / max(0.0004, 0.001))
    assert st.z("0-1", None) is None
    assert st.z("9-9", 0.05) is None


def test_uncalibrated(tmp_path):
    st = CalibrationStore(tmp_path / "cal.json")
    assert not st.is_calibrated()


OPT = ["0-1", "0-2", "1-3"]


def test_optional_links_silent_are_inactive():
    cal = EmptyCalibrator(LINKS, 10, optional_links=OPT)
    cal.start(100.0)
    _feed(cal, 100, none_links=("0-1", "1-3"))
    out = cal.finish()
    assert cal.inactive_links == ["0-1", "1-3"]
    assert "0-1" not in out and "1-3" not in out and "0-3" in out


def test_required_link_silent_still_raises_with_optionals():
    cal = EmptyCalibrator(LINKS, 10, optional_links=OPT)
    cal.start(100.0)
    _feed(cal, 100, none_links=("0-3", "0-1"))
    with pytest.raises(CalibrationError) as exc:
        cal.finish()
    assert exc.value.missing_links == ["0-3"]


def test_store_inactive_round_trip_and_is_calibrated(tmp_path):
    st = CalibrationStore(tmp_path / "c.json", links=LINKS)
    base = {link: LinkBaseline(0.01, 0.001, 50.0, -40.0) for link in LINKS if link != "0-2"}
    st.set_empty(base, 1.0, 10, ["0-2"])
    assert st.is_calibrated()
    assert st.z("0-2", 0.5) is None
    st.save()
    st2 = CalibrationStore(tmp_path / "c.json", links=LINKS)
    assert st2.load() and st2.inactive_links == ["0-2"] and st2.is_calibrated()


def test_old_file_without_inactive_links_loads(tmp_path):
    st = CalibrationStore(tmp_path / "c.json", links=LINKS)
    st.set_empty({link: LinkBaseline(0.01, 0.001, None, None) for link in LINKS}, 1.0, 10)
    st.save()
    p = tmp_path / "c.json"
    d = json.loads(p.read_text())
    d.pop("inactive_links")
    p.write_text(json.dumps(d))
    st2 = CalibrationStore(p, links=LINKS)
    assert st2.load() and st2.inactive_links == [] and st2.is_calibrated()
