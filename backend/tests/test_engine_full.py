import asyncio
import shutil
from pathlib import Path

import pytest
import yaml

from bvl.sensing import SensingEngine
from bvl.sensing.synth import SCENARIOS, drive, synth_lines

ROOM = Path(__file__).resolve().parent / "fixtures" / "room_square.yaml"   # square layout (A1.14); config/room.yaml is the diamond


class Rig:
    """A calibrated engine whose emitted events carry the engine time (`_t`)."""

    def __init__(self, tmp_path):
        with ROOM.open(encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)
        self.events = []
        self.now = None
        self.engine = SensingEngine(cfg, self._emit, calibration_path=tmp_path / "cal.json")

    def _emit(self, ev):
        self.events.append(dict(ev, _t=self.now))

    def tick(self, now):
        self.now = now
        self.engine.tick(now)

    def on_record(self, rec, ts):
        self.engine.on_record(rec, ts)

    def calibrate(self):
        async def run():
            task = asyncio.create_task(self.engine.calibrate_empty(10))
            await asyncio.sleep(0)
            last = drive(self, synth_lines([], 14, start_ts=1000.0))
            await task
            return last
        self.last = asyncio.run(run())
        self.events.clear()
        return self

    def play(self, name):
        segments, duration = SCENARIOS[name]
        self.start = self.last + 0.1
        self.last = drive(self, synth_lines(segments, duration, start_ts=self.start))
        return self

    def of(self, type_):
        return [e for e in self.events if e["type"] == type_]


@pytest.fixture(scope="module")
def calibration_file(tmp_path_factory):
    """One real 10 s empty-room calibration, shared by the tests of this module."""
    base = tmp_path_factory.mktemp("cal")
    Rig(base).calibrate()
    return base / "cal.json"


@pytest.fixture
def calibrated(tmp_path, calibration_file):
    def make(sub="a"):
        folder = tmp_path / sub
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(calibration_file, folder / "cal.json")
        rig = Rig(folder)
        assert rig.engine.state_fragment()["sensing"] == "ok"
        rig.last = 2000.0
        return rig
    return make


def test_a_walk_in(calibrated):
    rig = calibrated().play("in")
    doors = rig.of("door.cross")
    assert len(doors) == 1
    assert doors[0]["data"]["direction"] == "in"
    assert doors[0]["data"]["occupancy_after"] == 1
    desk_enter = [e for e in rig.of("zone.enter") if e["zone"] == "desk"]
    assert desk_enter
    assert abs(doors[0]["_t"] - desk_enter[0]["_t"]) <= 5.0
    f = rig.engine.state_fragment()
    assert f["occupancy"] == 1
    assert f["zones"]["desk"]["occupied"] or f["zones"]["desk"]["presumed"]
    assert desk_enter[0]["title"] == "Movement in Desk (DESK-01) zone"
    assert doors[0]["title"] == "Door: person entered"


def test_b_walk_in_and_out(calibrated):
    rig = calibrated().play("in_out")
    dirs = [(e["data"]["direction"], e["data"]["occupancy_after"]) for e in rig.of("door.cross")]
    assert dirs == [("in", 1), ("out", 0)]
    assert rig.engine.state_fragment()["occupancy"] == 0
    assert any(e["zone"] == "desk" for e in rig.of("zone.exit"))


@pytest.mark.parametrize("zone", ["door", "desk", "workbench", "rack"])
def test_c_single_zone(calibrated, zone):
    rig = calibrated(zone)
    segments, duration = SCENARIOS[f"zone_{zone}"]
    start = rig.last + 0.1
    seen = {}

    class Probe:
        def tick(self, now):
            rig.tick(now)
            if abs((now - start) - (segments[0].t0 + 10.0)) < 0.05:
                seen["f"] = rig.engine.state_fragment()

        def on_record(self, rec, ts):
            rig.on_record(rec, ts)

    drive(Probe(), synth_lines(segments, duration, start_ts=start))
    assert {e["zone"] for e in rig.of("zone.enter")} == {zone}
    assert seen["f"]["zones"][zone]["occupied"] is True


def test_d_tailgate_gap(calibrated):
    rig = calibrated().play("tailgate_gap")
    ins = [e for e in rig.of("door.cross") if e["data"]["direction"] == "in"]
    assert [e["data"]["occupancy_after"] for e in ins] == [1, 2]
    assert all(e["data"]["long_crossing"] is False for e in ins)
    gap = ins[1]["_t"] - ins[0]["_t"]
    assert 1.0 <= gap <= 8.0


def test_e_tailgate_merge(calibrated):
    rig = calibrated().play("tailgate_merge")
    ins = [e for e in rig.of("door.cross") if e["data"]["direction"] == "in"]
    assert len(ins) == 1
    assert ins[0]["data"]["long_crossing"] is True


def test_f_silent_before_calibration(tmp_path):
    rig = Rig(tmp_path)
    segments, duration = SCENARIOS["zone_desk"]
    drive(rig, synth_lines(segments, duration))
    assert not [e for e in rig.events if e["type"].startswith(("zone.", "door."))]


def test_g_reset_count(calibrated):
    rig = calibrated().play("in")
    rig.events.clear()
    rig.engine.reset_count()
    assert rig.engine.state_fragment()["occupancy"] == 0
    assert [e["zone"] for e in rig.of("zone.exit")] == ["desk"]


def test_h_no_id_or_ts(calibrated):
    rig = calibrated().play("in_out")
    assert rig.events
    for e in rig.events:
        assert "id" not in e and "ts" not in e
        assert e["layer"] == "physical" and e["source"] == "sensing" and e["severity"] == "info"
