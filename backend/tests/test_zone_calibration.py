import asyncio
from pathlib import Path

import numpy as np
import pytest
import yaml

from bvl.sensing import SensingEngine
from bvl.sensing.calibration import CalibrationError
from bvl.sensing.synth import Segment, drive, synth_lines
from bvl.sensing.zones import ZoneCalibrator
from four_boards import four_boards

ROOM = Path(__file__).resolve().parent / "fixtures" / "room_square.yaml"   # square layout (A1.14); config/room.yaml is the diamond


def _engine(tmp_path, events):
    with ROOM.open(encoding="utf-8") as fh:
        cfg = four_boards(yaml.safe_load(fh))
    return SensingEngine(cfg, events.append, calibration_path=tmp_path / "cal.json")


def _cos(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def test_unit_calibrator():
    cal = ZoneCalibrator("desk", 10)
    cal.start(0.0)
    for k in range(100):
        cal.add(0.1 * k, np.array([20, 0, 0, 0, 20, 20], float))
    for k in range(50):
        cal.add(10 + 0.1 * k, np.array([1, 0, 0, 0, 1, 1], float))   # gated (sum 3 < 8)
    vec = cal.finish()
    assert np.allclose(vec, [0.577, 0, 0, 0, 0.577, 0.577], atol=0.01)
    assert np.linalg.norm(vec) == pytest.approx(1.0)


def test_unit_not_enough_motion():
    cal = ZoneCalibrator("desk", 10)
    cal.start(0.0)
    for k in range(19):
        cal.add(0.1 * k, np.array([20, 0, 0, 0, 20, 20], float))
    with pytest.raises(CalibrationError):
        cal.finish()


def _calibrate_empty_then_desk(eng):
    async def run():
        task = asyncio.create_task(eng.calibrate_empty(10))
        await asyncio.sleep(0)
        last = drive(eng, synth_lines([], 14, start_ts=1000.0))
        await task
        task = asyncio.create_task(eng.calibrate_zone("desk", 10))
        await asyncio.sleep(0)
        drive(eng, synth_lines([Segment(0, 12, "desk")], 12, start_ts=last + 0.1))
        return await task
    return asyncio.run(run())


def test_engine_zone_calibration_and_reload(tmp_path):
    events = []
    eng = _engine(tmp_path, events)
    result = _calibrate_empty_then_desk(eng)
    assert result == {"kind": "zone", "zone": "desk", "seconds": 10}
    cal = eng.state_fragment()["calibration"]
    assert cal["zones"] == ["desk"]
    assert len(cal["templates"]["desk"]) == 6
    assert _cos(cal["templates"]["desk"], [1, 0, 0, 0, 1, 1]) > 0.99
    zone_events = [e for e in events if e["type"] == "sensing.calibrated" and e["data"].get("kind") == "zone"]
    assert len(zone_events) == 1
    assert zone_events[0]["data"] == {"kind": "zone", "zone": "desk", "seconds": 10}
    assert zone_events[0]["zone"] == "desk"
    assert eng.state_fragment()["sensing"] == "ok"

    other = _engine(tmp_path, [])
    assert np.allclose(other.classifier.templates["desk"], cal["templates"]["desk"])
    assert other.state_fragment()["calibration"]["zones"] == ["desk"]


def test_zone_before_empty_raises(tmp_path):
    eng = _engine(tmp_path, [])
    with pytest.raises(CalibrationError):
        asyncio.run(eng.calibrate_zone("desk", 10))


def test_wrong_zone_raises(tmp_path):
    eng = _engine(tmp_path, [])
    with pytest.raises(ValueError):
        asyncio.run(eng.calibrate_zone("kitchen", 10))


def test_calibrating_state_during_zone_calibration(tmp_path):
    eng = _engine(tmp_path, [])

    async def run():
        task = asyncio.create_task(eng.calibrate_empty(10))
        await asyncio.sleep(0)
        last = drive(eng, synth_lines([], 14))
        await task
        eng.begin_calibrate_zone("desk", 10)
        drive(eng, synth_lines([Segment(0, 3, "desk")], 3, start_ts=last + 0.1))
        return eng.state_fragment()["sensing"]

    assert asyncio.run(run()) == "calibrating"
