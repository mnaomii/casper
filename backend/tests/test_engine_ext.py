"""2-board layout (card A1.14): ESP32s at nodes 0 and 3, ext transmitters (laptop, phone) at nodes 1 and 2."""

import asyncio
import logging
from pathlib import Path

import pytest
import yaml

from bvl.ingest.parser import parse_line
from bvl.sensing.calibration import CalibrationError
from bvl.sensing import SensingEngine
from bvl.sensing.synth import SCENARIOS, drive, synth_lines

ROOM = Path(__file__).resolve().parent / "fixtures" / "room_square.yaml"   # square layout (A1.14); config/room.yaml is the diamond
ESP32 = (0, 3)
EXT = (1, 2)


def room_cfg():
    with ROOM.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def two_board(timed_lines):
    """Keep what the 2-board room really produces: only nodes 0 and 3 print lines (CSI from 0/3 and from
    the ext sources 1/2, plus their own HB); ext nodes have no port and print nothing."""
    out = []
    for t, line in timed_lines:
        node = int(line.split(",", 2)[1])
        if node in ESP32:
            out.append((t, line))
    return out


def make(tmp_path, events=None):
    events = [] if events is None else events
    return SensingEngine(room_cfg(), events.append, calibration_path=tmp_path / "cal.json"), events


def calibrate(engine, seconds=10, duration=14, start_ts=1000.0):
    async def run():
        task = asyncio.create_task(engine.calibrate_empty(seconds))
        await asyncio.sleep(0)
        last = drive(engine, two_board(synth_lines([], duration, start_ts=start_ts)))
        return await task, last
    return asyncio.run(run())


def test_room_links_and_kinds(tmp_path):
    eng, _ = make(tmp_path)
    f = eng.state_fragment()
    assert set(f["links"]) == {"0-1", "2-3", "0-3", "0-2", "1-3"}
    assert len(f["nodes"]) == 4
    assert {n: v["kind"] for n, v in f["nodes"].items()} == {"0": "esp32", "1": "ext", "2": "ext", "3": "esp32"}


def test_ext_nodes_online_from_csi(tmp_path):
    eng, _ = make(tmp_path)
    drive(eng, two_board(synth_lines([], 5)))
    f = eng.state_fragment()
    for n in ("0", "1", "2", "3"):
        assert f["nodes"][n]["online"], n
    for n in ("1", "2"):
        ext = f["nodes"][n]
        assert ext["kind"] == "ext"
        assert ext["chip"] is None and ext["fw"] is None and ext["channel"] is None
        assert ext["last_seen"] is None          # keeps the tamper silent check (last_seen based) off ext nodes
    for n in ("0", "3"):
        assert f["nodes"][n]["chip"] == "esp32" and f["nodes"][n]["last_seen"] is not None
    for link in ("0-1", "0-2", "1-3", "2-3", "0-3"):
        assert f["links"][link]["rate_hz"] > 0, link


def test_ext_node_goes_offline_when_its_traffic_stops(tmp_path):
    eng, _ = make(tmp_path)
    lines = [(t, line) for t, line in two_board(synth_lines([], 8)) if not (t >= 1004.0 and ",2," in line[:8])]
    drive(eng, lines)
    f = eng.state_fragment()
    assert f["nodes"]["1"]["online"]
    assert not f["nodes"]["2"]["online"]
    assert f["nodes"]["2"]["last_seen"] is None


def test_door_crossing_with_five_links(tmp_path):
    eng, events = make(tmp_path)
    calibrate(eng)
    assert eng.state_fragment()["sensing"] == "ok"
    segments, duration = SCENARIOS["in"]
    drive(eng, two_board(synth_lines(segments, duration, start_ts=2000.0, seed=3)))
    doors = [e for e in events if e["type"] == "door.cross"]
    assert len(doors) == 1
    assert doors[0]["data"]["direction"] == "in"


def test_workbench_without_side_link_logs_once(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="bvl.sensing"):
        make(tmp_path)
    msgs = [r.getMessage() for r in caplog.records if "workbench" in r.getMessage()]
    assert msgs == ["zone workbench has no side link (1-2): run zone calibration"]


def test_c6_receiver_uses_c6_layout(tmp_path):
    """After its HB says esp32c6, node 0's CSI is decoded with the C6 layout (no guard-band zeros)."""
    from test_csi_decode_c6 import C6_LEGACY_LAPTOP

    eng, _ = make(tmp_path)
    c6_line = C6_LEGACY_LAPTOP.replace("CSI,1,2,", "CSI,0,1,", 1)    # laptop (ext 1) -> C6 (node 0)
    eng.on_record(parse_line("HB,0,1000000,1,250000,50,0,40,6,esp32c6,0.1.0"), 1000.0)
    eng.on_record(parse_line(c6_line), 1000.1)
    amps = eng.tracker.last_amps("0-1")
    assert amps is not None and min(amps) > 0


def calibrate_with(engine, lines, seconds=10):
    async def run():
        task = asyncio.create_task(engine.calibrate_empty(seconds))
        await asyncio.sleep(0)
        drive(engine, lines)
        return await task
    return asyncio.run(run())


def test_calibration_with_one_ext_node_silent(tmp_path, caplog):
    eng, events = make(tmp_path)
    lines = two_board(synth_lines([], 14, mute={1: (0.0, 99.0)}))
    with caplog.at_level(logging.WARNING, logger="bvl.sensing"):
        result = calibrate_with(eng, lines)
    assert set(result["inactive_links"]) == {"0-1", "1-3"}
    assert any("inactive" in r.getMessage() for r in caplog.records)
    f = eng.state_fragment()
    assert f["sensing"] == "ok"
    assert set(f["calibration"]["inactive_links"]) == {"0-1", "1-3"}
    cal_ev = [e for e in events if e["type"] == "sensing.calibrated"][0]
    assert cal_ev["severity"] == "low" and cal_ev["data"]["inactive_links"]
    eng2 = SensingEngine(room_cfg(), lambda e: None, calibration_path=tmp_path / "cal.json")
    assert eng2.state_fragment()["sensing"] == "ok"


def test_calibration_with_all_ext_silent_keeps_engine_running(tmp_path):
    eng, events = make(tmp_path)
    mute = {1: (0.0, 999.0), 2: (0.0, 999.0)}
    result = calibrate_with(eng, two_board(synth_lines([], 14, mute=mute)))
    assert set(result["inactive_links"]) == {"0-1", "2-3", "0-2", "1-3"}
    assert eng.state_fragment()["sensing"] == "ok"
    segments, duration = SCENARIOS["in"]
    seen = []
    orig = eng.tick

    def tick(now):
        orig(now)
        seen.append(eng.state_fragment()["links"]["0-3"]["active"])

    eng.tick = tick
    drive(eng, two_board(synth_lines(segments, duration, start_ts=2000.0, seed=3, mute=mute)))
    # only the door link is left: it still goes active (an IN needs inside activity on another link)
    assert any(seen)
    assert all(eng.state_fragment()["links"][link]["z"] == 0.0 for link in ("0-1", "2-3", "0-2", "1-3"))


def test_calibration_with_one_ext_silent_door_and_zones_still_work(tmp_path):
    eng, events = make(tmp_path)
    mute = {1: (0.0, 999.0)}
    calibrate_with(eng, two_board(synth_lines([], 14, mute=mute)))
    segments, duration = SCENARIOS["in"]
    drive(eng, two_board(synth_lines(segments, duration, start_ts=2000.0, seed=3, mute=mute)))
    assert [e for e in events if e["type"] == "door.cross"]
    assert any(e["type"].startswith("zone.") for e in events)


def test_calibration_fails_when_door_link_silent(tmp_path):
    eng, _ = make(tmp_path)
    lines = [(t, ln) for t, ln in two_board(synth_lines([], 14))
             if not ln.startswith(("CSI,0,3,", "CSI,3,0,"))]
    with pytest.raises(CalibrationError) as exc:
        calibrate_with(eng, lines)
    assert exc.value.missing_links == ["0-3"]
    assert eng.state_fragment()["sensing"] == "uncalibrated"
