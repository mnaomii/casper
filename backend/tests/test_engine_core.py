import asyncio
from pathlib import Path

import pytest
import yaml

from bvl.sensing import SensingEngine
from bvl.sensing.calibration import CalibrationError
from bvl.sensing.synth import Segment, drive, synth_lines
from four_boards import four_boards

ROOM = Path(__file__).resolve().parent / "fixtures" / "room_square.yaml"   # square layout (A1.14); config/room.yaml is the diamond
FRAGMENT_KEYS = {"sensing", "occupancy", "zones", "links", "nodes", "calibration"}


def room_cfg():
    with ROOM.open(encoding="utf-8") as fh:
        return four_boards(yaml.safe_load(fh))


def make(tmp_path, events=None):
    events = [] if events is None else events
    return SensingEngine(room_cfg(), events.append, calibration_path=tmp_path / "cal.json"), events


class Recorder:
    """Wraps an engine; records state_fragment() after every tick."""

    def __init__(self, engine):
        self.engine = engine
        self.frames = []

    def tick(self, now):
        self.engine.tick(now)
        self.frames.append((now, self.engine.state_fragment()))

    def on_record(self, rec, ts):
        self.engine.on_record(rec, ts)

    def __getattr__(self, name):
        return getattr(self.engine, name)


def calibrate(engine, seconds=10, duration=14, start_ts=1000.0):
    async def run():
        task = asyncio.create_task(engine.calibrate_empty(seconds))
        await asyncio.sleep(0)
        lines = synth_lines([], duration, start_ts=start_ts)
        last = drive(engine, lines)
        return await task, last
    return asyncio.run(run())


def test_fresh_engine(tmp_path):
    eng, _ = make(tmp_path)
    f = eng.state_fragment()
    assert set(f) == FRAGMENT_KEYS
    assert f["sensing"] == "uncalibrated"
    assert len(f["links"]) == 6
    assert set(f["nodes"]) == {"0", "1", "2", "3"}
    assert not any(n["online"] for n in f["nodes"].values())
    assert f["occupancy"] == 0
    assert set(f["zones"]) == {"door", "desk", "workbench", "rack"}
    assert set(f["calibration"]) == {"empty_at", "inactive_links", "zones", "baseline", "templates"}
    assert set(f["links"]["0-1"]) == {"z", "active", "rate_hz", "rssi"}
    assert set(f["nodes"]["0"]) == {"online", "last_seen", "chip", "fw", "rx_rate", "port", "channel", "kind"}


def test_live_nodes_and_rates(tmp_path):
    eng, _ = make(tmp_path)
    drive(eng, synth_lines([], 5))
    f = eng.state_fragment()
    for n in f["nodes"].values():
        assert n["online"] is True
        assert n["chip"] == "esp32"
        assert n["fw"] == "0.1.0"
        assert n["channel"] == 11
    for link in f["links"].values():
        assert 45 <= link["rate_hz"] <= 55
    assert 135 <= f["nodes"]["0"]["rx_rate"] <= 165
    assert f["sensing"] == "uncalibrated"


def test_calibration_and_reload(tmp_path):
    eng, events = make(tmp_path)
    rec = Recorder(eng)
    result, _ = calibrate(rec)
    assert result == {"kind": "empty", "seconds": 10}
    f = eng.state_fragment()
    assert f["sensing"] == "ok"
    assert isinstance(f["calibration"]["empty_at"], float)
    assert set(f["calibration"]["baseline"]) == set(eng.links)
    assert any(fr["sensing"] == "calibrating" for _, fr in rec.frames)
    cal_events = [e for e in events if e["type"] == "sensing.calibrated"]
    assert len(cal_events) == 1
    assert cal_events[0]["data"] == {"kind": "empty", "seconds": 10}
    assert cal_events[0]["layer"] == "physical" and cal_events[0]["source"] == "sensing"
    assert (tmp_path / "cal.json").exists()
    other, _ = make(tmp_path)
    assert other.state_fragment()["sensing"] == "ok"


def test_calibrating_state_sync(tmp_path):
    eng, _ = make(tmp_path)
    eng.begin_calibrate_empty(10)
    lines = synth_lines([], 5)
    drive(eng, lines, until=lines[0][0] + 5)
    assert eng.state_fragment()["sensing"] == "calibrating"


def test_door_link_activity_after_calibration(tmp_path):
    eng, _ = make(tmp_path)
    _, last = calibrate(eng)
    start = last + 0.1
    rec = Recorder(eng)
    drive(rec, synth_lines([Segment(2, 6, "outside")], 10, start_ts=start))
    on_times = [t - start for t, f in rec.frames if f["links"]["0-3"]["active"]]
    assert on_times, "door link never became active"
    assert 2.3 <= on_times[0] <= 3.5
    for _, f in rec.frames:
        for link in ("0-1", "1-2", "2-3", "0-2", "1-3"):
            assert f["links"][link]["active"] is False, link
    # Window (1 s) + z_off_s (1.5 s) + margin after the segment ends at 6 s.
    late = [f["links"]["0-3"]["active"] for t, f in rec.frames if t - start >= 9.2]
    assert late and not any(late)


def test_replay_flag(tmp_path):
    eng, _ = make(tmp_path)
    calibrate(eng)
    eng.set_replay(True)
    assert eng.state_fragment()["sensing"] == "replay"
    eng.set_replay(False)
    assert eng.state_fragment()["sensing"] == "ok"


def test_calibration_fails_with_muted_node(tmp_path):
    eng, events = make(tmp_path)

    async def run():
        task = asyncio.create_task(eng.calibrate_empty(10))
        await asyncio.sleep(0)
        drive(eng, synth_lines([], 14, mute={2: (0, 20)}))
        return await task

    with pytest.raises(CalibrationError):
        asyncio.run(run())
    assert eng.state_fragment()["sensing"] == "uncalibrated"
    assert not [e for e in events if e["type"] == "sensing.calibrated"]


def test_second_calibration_rejected(tmp_path):
    eng, _ = make(tmp_path)

    async def run():
        task = asyncio.create_task(eng.calibrate_empty(10))
        await asyncio.sleep(0)
        with pytest.raises(RuntimeError):
            await eng.calibrate_empty(10)
        task.cancel()

    asyncio.run(run())


def test_set_node_port_and_debug_amps(tmp_path):
    eng, _ = make(tmp_path)
    eng.set_node_port(1, "COM5")
    drive(eng, synth_lines([], 1))
    assert eng.state_fragment()["nodes"]["1"]["port"] == "COM5"
    amps = eng.debug_amplitudes("0-1")
    assert len(amps) == 52
    assert eng.debug_amplitudes("9-9") is None
