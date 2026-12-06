"""Smoothed dot, recorded path and the "Where they went" report / export (card A1.16)."""
import time

import pytest
from fastapi.testclient import TestClient

from app import create_app
from bvl.core import track_report as tr
from bvl.core.events import make_event
from bvl.sensing.track import Smoother, TrackFeed, TrackRecorder, centre

# diamond layout: laptop (1) at the door on top, phone (2) at the bottom, C6 (0) left, CAM (3) right
NODES = {"0": (0.0, 1.5), "1": (1.5, 0.0), "2": (1.5, 3.0), "3": (3.0, 1.5)}
ROOM = {"room": {"side_m": 3.0}, "nodes": {int(k): {"name": f"N{k}", "pos": list(v)} for k, v in NODES.items()},
        "links": ["0-1", "2-3", "0-3", "0-2", "1-3"], "door": {"link": ["0-1", "1-3"], "side": "top"},
        "zones": {"rack": {"label": "Server rack", "polygon": [[0, 3], [3, 3], [1.5, 1.5]]}},
        "sensing": {"track_smooth_s": 1.0}}


def test_centre_matches_the_dashboard_formula():
    assert centre({"0-1": 2.4, "1-3": 2.4}, NODES) is None           # summed weight 0.8 < 1: no dot
    assert centre({"0-2": 5.0}, NODES) is None                       # one link cannot place a position
    assert centre({"0-3": 12.0}, NODES) is None                      # C6-CAM alone: was the dot in the centre
    x, y, w, spread = centre({"0-2": 5.0, "2-3": 5.0}, NODES)
    assert (x, y, w, spread) == (1.5, 2.25, 6.0, 0.75)               # between the two phone links
    x, y, w, _ = centre({"0-2": 200.0, "2-3": 20.0}, NODES)          # capped at 20: both weigh 18
    assert (x, y, w) == (1.5, 2.25, 36.0)
    assert centre({"0-2": None, "9-9": 30}, NODES) is None           # unknown links and None ignored


def test_smoother_weighted_mean_of_the_last_second_and_reset():
    s = Smoother(1.0)
    assert s.update(0.0, (0.0, 0.0, 1.0, 0)) == (0.0, 0.0)
    assert s.update(0.2, (3.0, 0.0, 2.0, 0)) == (2.0, 0.0)          # (0*1 + 3*2) / 3
    assert s.update(1.5, (3.0, 3.0, 1.0, 0)) == (3.0, 3.0)           # older than 1 s dropped
    assert s.update(1.7, None) is None                                # no motion: history cleared
    assert s.update(1.8, (1.0, 1.0, 5.0, 0)) == (1.0, 1.0)           # restarts from the new position only


def test_recorder_memory_and_day_file(tmp_path):
    now = time.time()
    rec = TrackRecorder(tmp_path)
    for i in range(5):
        rec.append(now + i * 0.2, 1.0 + i, 2.0, "rack" if i < 3 else None)
    rec.flush()
    assert [p["x"] for p in rec.points(now - 0.01, now + 0.5)] == [1.0, 2.0, 3.0]
    assert rec.path_for(now).exists()
    fresh = TrackRecorder(tmp_path)                                   # after a restart: read back from the file
    pts = fresh.points(now - 1, now + 2)
    assert [p["x"] for p in pts] == [1.0, 2.0, 3.0, 4.0, 5.0] and pts[0]["zone"] == "rack"
    rec.close()


def test_feed_publishes_and_records_only_with_sensing_ok(tmp_path):
    feed = TrackFeed(ROOM, tmp_path)
    frag = {"sensing": "ok", "links": {"0-2": {"z": 12.0}, "2-3": {"z": 12.0}},
            "zones": {"rack": {"occupied": True}}}
    out = feed.tick(100.0, frag)
    assert out == {"pos": [1.5, 2.25], "spread": 0.75}
    assert feed.tick(100.2, {**frag, "sensing": "uncalibrated"}) is None
    assert feed.tick(100.4, {**frag, "links": {"0-3": {"z": 15.0}}}) is None             # single link: no dot
    assert feed.tick(100.6, {**frag, "links": {"0-2": {"z": 3.5}, "2-3": {"z": 3.5}}}) is None   # under the gate
    pts = feed.points(99, 101)
    assert len(pts) == 1 and pts[0]["zone"] == "rack"
    feed.recorder.close()


def ev(type_, ts, **kw):
    return {"type": type_, "ts": ts, **kw}


def test_episode_window_from_entry_to_empty_room():
    alert = ev("alert.x", 1003.0)
    detect = [ev("door.cross", 1000.0, data={"direction": "in"}), alert]
    events = detect + [ev("door.cross", 1050.0, data={"direction": "out", "occupancy_after": 1}),
                       ev("door.cross", 1060.0, data={"direction": "out", "occupancy_after": 0})]
    assert tr.episode_window(alert, detect, events, now=5000.0) == (1000.0, 1060.0)
    assert tr.episode_window(alert, [alert], [alert], now=5000.0) == (993.0, 1293.0)   # no entry: 10 s before, 5 min
    assert tr.episode_window(alert, detect, detect, now=1020.0) == (1000.0, 1020.0)   # still going: until now


def test_zone_visits_pair_enter_and_exit():
    events = [ev("zone.enter", 10.0, zone="door"), ev("zone.exit", 14.0, zone="door"),
              ev("zone.enter", 14.0, zone="rack"), ev("zone.enter", 99.0, zone="desk")]
    v = tr.zone_visits(events, 0, 50, {"rack": "Server rack"})
    assert [(x["zone"], x["label"], x["enter"], x["exit"]) for x in v] == [
        ("door", "door", 10.0, 14.0), ("rack", "Server rack", 14.0, None)]


def test_svg_and_csv():
    pts = [{"ts": 1000.0 + i, "x": 1.5, "y": 0.5 + i * 0.3, "zone": "rack"} for i in range(8)]
    t = {"start": 1000.0, "end": 1008.0, "points": pts, "visits": [], "room": ROOM}
    svg = tr.render_svg(t)
    assert svg.startswith("<svg") and "<polyline" in svg and svg.count("<circle") >= 4 + 2
    assert "No position" in tr.render_svg({**t, "points": []})
    lines = tr.render_csv(t).strip().splitlines()
    assert lines[0] == "time,ts,x_m,y_m,zone" and len(lines) == 9 and lines[1].endswith(",1.5,0.5,rack")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN", raising=False)
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    return TestClient(create_app(root=tmp_path, start_background=False))


def put(rt, ts, type_, title, **kw):
    e = make_event(type_, source="test", title=title, clock=lambda: ts, **kw)
    rt.bus.publish(e)
    return e["id"]


def test_report_has_the_path_and_a_csv(client):
    rt = client.app.state.rt
    rt.track.nodes = NODES
    rt.room_cfg = ROOM
    door = put(rt, 1000.0, "door.cross", "Door: person entered", zone="door", data={"direction": "in"})
    for i in range(10):
        rt.track.recorder.append(1000.0 + i * 0.5, 1.5, 0.3 + i * 0.25, "door" if i < 4 else "rack")
    put(rt, 1001.0, "zone.enter", "Movement in Server rack", zone="rack")
    alert = put(rt, 1002.0, "alert.tailgate", "Entry without badge", severity="high", zone="door", related=[door],
                data={"explanation": "x"})
    put(rt, 1006.0, "door.cross", "Door: person left", zone="door", data={"direction": "out", "occupancy_after": 0})
    html = client.get(f"/api/report/{alert}").text
    assert "Where they went" in html and "<polyline" in html and f"/api/report/{alert}?format=csv" in html
    assert "Server rack" in html
    csv_r = client.get(f"/api/report/{alert}?format=csv")
    assert csv_r.status_code == 200 and csv_r.headers["content-type"].startswith("text/csv")
    assert len(csv_r.text.strip().splitlines()) == 1 + 10                 # all positions from 1000 to 1006
    assert "## Where they went" in client.get(f"/api/report/{alert}?format=md").text
    rt.track.recorder.close()


def test_export_needs_the_token_and_returns_a_file(client):
    rt = client.app.state.rt
    rt.track.nodes = NODES
    rt.room_cfg = ROOM
    now = time.time()
    for i in range(6):
        rt.track.recorder.append(now - 30 + i, 1.0, 1.0 + i * 0.2, None)
    assert client.get("/api/track/export").status_code == 401
    r = client.get("/api/track/export?minutes=5", headers={"Authorization": "Bearer t"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "<polyline" in r.text and "data:text/csv" in r.text
    c = client.get("/api/track/export?minutes=5&format=csv", headers={"Authorization": "Bearer t"})
    assert len(c.text.strip().splitlines()) == 1 + 6
    rt.track.recorder.close()
