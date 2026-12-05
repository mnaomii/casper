import asyncio
import functools
import json

import pytest
from fastapi.testclient import TestClient

from app import create_app
from bvl.core import ingest_glue

AUTH = {"Authorization": "Bearer t"}


@pytest.fixture(autouse=True)
def no_real_ports(monkeypatch):
    """A's real SerialSource, but it never sees a port: tests must not open boards plugged into a dev laptop."""
    monkeypatch.delenv("BVL_START_MODE", raising=False)
    if ingest_glue.SerialSource is not None:
        monkeypatch.setattr(ingest_glue, "SerialSource",
                            functools.partial(ingest_glue.SerialSource, list_ports=lambda: [], poll_s=0.05))


def make_app(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    return create_app(root=tmp_path, start_background=False)


@pytest.fixture
def client(tmp_path, monkeypatch):
    with TestClient(make_app(tmp_path, monkeypatch)) as c:  # one loop for every request: replay tasks survive
        yield c


def recording(root, name="normal.jsonl"):
    (root / "recordings").mkdir(exist_ok=True)
    path = root / "recordings" / name
    path.write_text("".join(json.dumps({"t": t, "port": "COM5", "line": "LOG,0,I,x"}) + "\n" for t in (0, 100)))
    return path


def mode(client, **body):
    return client.post("/api/control/mode", json=body, headers=AUTH)


def zones(client):
    return client.get("/api/state").json()["zones"]


def inject_enter(client, zone="desk"):
    client.post("/api/events", json={"type": "zone.enter", "source": "sim", "title": "t", "zone": zone}, headers=AUTH)


def test_sim_sets_state_and_publishes(client):
    r = mode(client, mode="sim")
    assert (r.status_code, r.json()) == (200, {"mode": "sim"})
    assert client.get("/api/state").json()["mode"] == "sim"
    ev = [e for e in client.get("/api/events").json() if e["type"] == "system.mode"][-1]
    assert (ev["data"], ev["layer"], ev["severity"], ev["source"], ev["title"]) == (
        {"mode": "sim"}, "system", "info", "operator", "Mode: SIM")


def test_mode_needs_token(client):
    assert client.post("/api/control/mode", json={"mode": "sim"}).status_code == 401
    assert client.get("/api/state").json()["mode"] == "live"


@pytest.mark.parametrize("body", [{"mode": "fast"}, {}, {"mode": "replay"}, {"mode": "replay", "file": ""},
                                  {"mode": "replay", "file": 5}, {"mode": "replay", "file": "../secret"},
                                  {"mode": "replay", "file": "recordings/../config/room.yaml"},
                                  {"mode": "replay", "file": "recordings/missing.jsonl"},
                                  {"mode": "replay", "file": "recordings"}])
def test_bad_body_422(client, body):
    assert mode(client, **body).status_code == 422
    assert client.get("/api/state").json()["mode"] == "live"


def test_replay_absolute_path_outside_422(client, tmp_path):
    outside = tmp_path / "secret.jsonl"
    outside.write_text("{}\n")
    assert mode(client, mode="replay", file=str(outside)).status_code == 422


def test_replay_inside_recordings(client, tmp_path):
    rec = recording(tmp_path)
    assert mode(client, mode="replay", file="recordings/normal.jsonl").json() == {"mode": "replay"}
    assert mode(client, mode="replay", file=str(rec)).json() == {"mode": "replay"}  # absolute inside is fine
    assert client.get("/api/state").json()["mode"] == "replay"
    assert mode(client, mode="sim").json() == {"mode": "sim"}


def test_start_mode_env(tmp_path, monkeypatch):
    monkeypatch.setenv("BVL_START_MODE", "sim")
    assert make_app(tmp_path, monkeypatch).state.rt.state.mode == "sim"
    monkeypatch.setenv("BVL_START_MODE", "replay")  # replay needs a file: only via the API
    with pytest.raises(RuntimeError):
        create_app(root=tmp_path, start_background=False)


def test_sim_zones_follow_injection_only_in_sim(client):
    mode(client, mode="sim")
    inject_enter(client)
    assert zones(client)["desk"]["occupied"] is True
    mode(client, mode="live")
    before = zones(client)
    inject_enter(client, "rack")
    assert zones(client) == before and before["rack"]["occupied"] is False
    mode(client, mode="sim")  # entering sim starts from empty zones
    assert zones(client)["desk"]["occupied"] is False


def test_sources_switch_cleanly(tmp_path, monkeypatch):
    """Never two sources at once, and no boards attached is not an error."""
    glue = make_app(tmp_path, monkeypatch).state.rt.ingest
    if glue.pipeline is None or ingest_glue.SerialSource is None:
        pytest.skip("A's ingest pipeline or serial source not installed")
    a, b = recording(tmp_path, "a.jsonl"), recording(tmp_path, "b.jsonl")

    async def run():
        await glue.set_mode("live")
        serial = glue.serial
        assert serial is not None and glue.pipeline._replay_task is None
        await glue.set_mode("live")  # idempotent: still one serial source
        assert glue.serial is serial
        await glue.set_mode("replay", str(a))
        first = glue.pipeline._replay_task
        assert glue.serial is None and not serial._discovery.is_alive() and not first.done()
        await glue.set_mode("replay", str(b))
        assert first.done() and not glue.pipeline._replay_task.done()
        second = glue.pipeline._replay_task
        await glue.set_mode("live")
        assert second.done() and glue.pipeline._replay_task is None and glue.serial._discovery.is_alive()
        await glue.set_mode("sim")
        assert glue.serial is None and glue.pipeline._replay_task is None

    asyncio.run(run())
