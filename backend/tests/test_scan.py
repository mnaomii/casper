"""Room scan (card A1.16a): image maths, session phases, API."""

import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient

from app import create_app
from bvl.ingest.parser import CsiRecord
from bvl.sensing import SensingEngine
from bvl.sensing.scan import compute_image, spot_list

ROOT = Path(__file__).resolve().parents[2]
ROOM = yaml.safe_load((ROOT / "config" / "room.yaml").read_text(encoding="utf-8"))
RX = {0: (0.0, 1.5), 3: (3.0, 1.5)}
CFG = {"pixel_m": 0.25, "ellipse_m": 0.15, "alpha": 1.0}
BOX = (0.5, 1.0)        # the 0.5 x 0.5 m obstacle spans 0.5..1.0 in x and y


def crosses(a, b, lo=BOX[0], hi=BOX[1]):
    return any(lo <= a[0] + (b[0] - a[0]) * t <= hi and lo <= a[1] + (b[1] - a[1]) * t <= hi
               for t in np.linspace(0, 1, 200))


def scan_dict(label, rng, box, sigma=1.0):
    spots = []
    for s in spot_list(3.0, 0.75):
        lines = {}
        for r, p in RX.items():
            d = max(np.hypot(s["x"] - p[0], s["y"] - p[1]), 0.1)
            m = -40 - 20 * np.log10(d) - (6.0 if box and crosses((s["x"], s["y"]), p) else 0) + rng.normal(0, sigma)
            lines[str(r)] = {"ok": True, "mean": float(m), "std": 1.0, "n": 20}
        spots.append({**s, "ok": True, "lines": lines})
    return {"label": label, "spots": spots}


def test_spots_serpentine():
    s = spot_list(3.0, 0.75)
    assert [x["label"] for x in s][:8] == ["A1", "B1", "C1", "D1", "D2", "C2", "B2", "A2"]
    assert (s[6]["x"], s[6]["y"]) == (1.125, 1.125)


def test_diff_locates_box():
    rng = np.random.default_rng(1)
    img = compute_image(scan_dict("reference", rng, False), scan_dict("current", rng, True), RX, 3.0, CFG)
    assert img["mode"] == "diff" and len(img["values"]) == 144 and img["max_db"] > 0
    assert np.hypot(img["peak"]["x"] - 0.75, img["peak"]["y"] - 0.75) < 0.75


def test_noise_only_is_blank():
    rng = np.random.default_rng(3)
    img = compute_image(scan_dict("reference", rng, False, 0.25), scan_dict("current", rng, False, 0.25), RX, 3.0,
                        {**CFG, "min_db": 3.0})
    assert img["peak"] is None and set(img["values"]) == {0.0} and img["max_db"] < 3.0 and img["lines"] == 32


def test_bad_scan_file_is_skipped(tmp_path):
    from bvl.sensing.scan import ScanSession

    (tmp_path / "reference.json").write_text('{"spots": [1]}')
    (tmp_path / "current.json").write_text("[]")
    s = ScanSession({}, 3.0, RX, tmp_path)
    assert s.scans == {} and s.fragment()["image"] is None


def test_model_mode_and_too_few_lines():
    rng = np.random.default_rng(2)
    img = compute_image(None, scan_dict("current", rng, True), RX, 3.0, CFG)
    assert img["mode"] == "model" and img["lines"] == 32
    sc = scan_dict("current", rng, True)
    sc["spots"] = sc["spots"][:1]
    assert compute_image(None, sc, RX, 3.0, CFG) is None


def rec(src, node, rssi=-50):
    return CsiRecord(node=node, src=src, seq=0, rssi=rssi, noise_floor=0, rate=0, sig_mode=0, mcs=0, cwb=0,
                     channel=6, ts_us=0, first_word_invalid=0, len=0, hex="")


def test_session_phases_and_file(tmp_path):
    cfg = {**ROOM, "scan": {**ROOM["scan"], "grid_m": 1.5}}        # 2 x 2 spots
    eng = SensingEngine(cfg, lambda e: None, calibration_path=tmp_path / "cal.json")
    with pytest.raises(ValueError):
        eng.begin_scan("bad")
    eng.begin_scan("reference")
    with pytest.raises(RuntimeError):
        eng.begin_scan("current")
    with pytest.raises(RuntimeError):
        eng.begin_calibrate_empty(5)
    t, phases = 0.0, []
    while eng.state_fragment()["scan"]["active"]:
        f = eng.state_fragment()["scan"]
        phases.append((f["spot"]["label"], f["phase"]))
        for _ in range(3):                       # packets in every phase; only capture counts
            eng.on_record(rec(1, 0), t)         # not the mover
            if f["done"] != 3:                   # spot A2: nothing heard at all
                eng.on_record(rec(2, 0), t)
                if f["done"] != 1:               # spot B1: receiver 3 never heard it
                    eng.on_record(rec(2, 3), t)
        t += 1.0
        eng.tick(t)
        assert t < 100
    assert [p for p in phases if p[0] == "A1"][:6] == [("A1", "settle")] * 5 + [("A1", "capture")]
    saved = json.loads((tmp_path / "scans" / "reference.json").read_text())
    assert [s["label"] for s in saved["spots"]] == ["A1", "B1", "B2", "A2"]
    assert [s["ok"] for s in saved["spots"]] == [True, True, True, False]
    assert [s["lines"]["3"]["ok"] for s in saved["spots"]] == [True, False, True, False]
    assert saved["spots"][0]["lines"]["0"]["n"] == 15
    f = eng.state_fragment()["scan"]
    assert (f["active"], f["phase"], f["has_reference"], f["has_current"], f["total"]) == (False, None, True, False, 4)
    assert [s["ok"] for s in f["spots"]] == [True, True, True, False]
    assert SensingEngine(cfg, lambda e: None, calibration_path=tmp_path / "cal.json").state_fragment()["scan"]["has_reference"]


AUTH = {"Authorization": "Bearer t"}


def test_api(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    client = TestClient(create_app(root=tmp_path, start_background=False))
    rt = client.app.state.rt
    rt.sensing = SensingEngine(ROOM, lambda e: None, calibration_path=tmp_path / "cal.json")
    rt.state.armed = True
    assert client.post("/api/control/scan_start", json={"label": "reference"}, headers=AUTH).status_code == 409
    rt.state.armed = False
    assert client.post("/api/control/scan_start", json={"label": "x"}, headers=AUTH).status_code == 422
    assert client.post("/api/control/scan_start", json={"label": "reference"}, headers=AUTH).json() == {"ok": True}
    assert rt.sensing.state_fragment()["scan"]["active"]
    assert client.post("/api/control/scan_start", json={"label": "current"}, headers=AUTH).status_code == 409
    assert client.post("/api/control/scan_stop", headers=AUTH).json() == {"ok": True}
    assert not rt.sensing.state_fragment()["scan"]["active"]


def test_scan_walk_raises_no_door_events(tmp_path):
    from test_engine_ext import calibrate, room_cfg, two_board
    from bvl.sensing.synth import SCENARIOS, drive, synth_lines

    eng = SensingEngine({**room_cfg(), "scan": {}}, (events := []).append, calibration_path=tmp_path / "cal.json")
    calibrate(eng)
    segments, duration = SCENARIOS["in"]
    eng.begin_scan("reference")
    drive(eng, two_board(synth_lines(segments, duration, start_ts=2000.0, seed=3)))
    assert not [e for e in events if e["type"] in ("door.cross", "zone.enter")] and eng.occupancy.count == 0
    assert eng.state_fragment()["links"]["0-3"]["rate_hz"] > 0      # link stats keep flowing
    eng.occupancy.count = 2
    eng.stop_scan()
    assert eng.occupancy.count == 0
    drive(eng, two_board(synth_lines(segments, duration, start_ts=3000.0, seed=3)))
    assert [e["data"]["direction"] for e in events if e["type"] == "door.cross"] == ["in"]
