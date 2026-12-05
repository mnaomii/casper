import asyncio

import pytest
from fastapi.testclient import TestClient

from app import create_app
from bvl.core import sim
from bvl.core.engine import RuleEngine

AUTH = {"Authorization": "Bearer t"}
NAMES = ["normal", "tailgate", "empty_room", "ghost_usb", "blind", "exfil", "radio"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    c = TestClient(create_app(root=tmp_path, start_background=False))
    c.app.state.rt.engine = RuleEngine(c.app.state.rt, [])  # stub rule list: no other role's rules
    return c


@pytest.fixture
def rt(client):
    rt = client.app.state.rt
    rt.state.set_mode("sim")
    return rt


@pytest.fixture
def fast(monkeypatch):
    async def no_sleep(_s):
        pass

    monkeypatch.setattr(sim.asyncio, "sleep", no_sleep)


def types(rt):
    return [e["type"] for e in rt.bus.since(0, 1000)]


def test_all_scenarios_listed_and_duration(client):
    got = client.get("/api/sim/scenarios").json()["scenarios"]
    assert [s["name"] for s in got] == NAMES
    assert sim.scenario_duration("tailgate") == 4.5


def test_ghost_usb_order(rt, fast):
    asyncio.run(sim.run_scenario(rt, "ghost_usb"))
    got = [t for t in types(rt) if t in ("door.cross", "zone.enter", "usb.inserted")]
    assert got == ["door.cross", "zone.enter", "usb.inserted"]


def test_normal_end_state(rt, fast):
    asyncio.run(sim.run_scenario(rt, "normal"))
    snap = rt.state.snapshot()
    assert snap["occupancy"] == 1 and snap["zones"]["desk"]["occupied"]
    assert not [t for t in types(rt) if t.startswith("alert.")]


def test_blind_sets_sensing(rt, fast):
    asyncio.run(sim.run_scenario(rt, "blind"))
    assert "blinded" in str(rt.state.snapshot()["sensing"])


def test_reset_clears_zones(rt, fast):
    asyncio.run(sim.run_scenario(rt, "ghost_usb"))
    asyncio.run(sim.run_scenario(rt, "blind"))
    assert not rt.state.snapshot()["zones"]["desk"]["occupied"]


def test_radio_lines_fed_as_sim(rt, fast):
    calls = []
    rt.ingest = type("I", (), {"feed_line": lambda self, line, origin="live": calls.append(origin)})()
    asyncio.run(sim.run_scenario(rt, "radio"))
    assert calls == ["sim"] * 35 and "radio.rogue_ap" in types(rt)


def test_route_needs_token_and_sim_mode(client, rt):
    assert client.post("/api/sim/scenario", json={"name": "blind"}).status_code == 401
    assert client.post("/api/sim/scenario", json={"name": "nope"}, headers=AUTH).status_code == 404
    rt.state.set_mode("live")
    r = client.post("/api/sim/scenario", json={"name": "blind"}, headers=AUTH)
    assert r.status_code == 409 and r.json() == {"detail": "switch to sim mode first"}


def test_route_starts_then_409_while_running(client, rt):
    with client:  # one event loop for both requests, so the background task survives between them
        r = client.post("/api/sim/scenario", json={"name": "tailgate"}, headers=AUTH)
        assert r.json() == {"started": "tailgate", "duration_s": 4.5}
        r = client.post("/api/sim/scenario", json={"name": "tailgate"}, headers=AUTH)
        assert r.status_code == 409 and r.json() == {"detail": "scenario already running"}
