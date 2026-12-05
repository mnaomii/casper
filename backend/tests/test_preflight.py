import httpx
import pytest
from fastapi.testclient import TestClient

from app import create_app
from bvl.core import preflight

NAMES = ["backend", "token", "nodes_online", "channel", "firmware_same", "link_rates", "calibration_fresh",
         "agent_connected", "portal", "hosts_ping", "mode_live", "disk_space", "clock", "no_isolated"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200))
    monkeypatch.setattr(preflight, "_ping", lambda ip: True)
    app = create_app(root=tmp_path, start_background=False)
    with TestClient(app) as c:
        yield c, app.state.rt


def get(c, **kw):
    r = c.get("/api/preflight", **kw)
    assert r.status_code == 200
    return {x["name"]: x for x in r.json()["checks"]}


def test_names_order_and_fresh_state(env):
    c, rt = env
    r = c.get("/api/preflight").json()["checks"]
    assert [x["name"] for x in r] == NAMES
    by = {x["name"]: x for x in r}
    assert not by["nodes_online"]["ok"] and by["backend"]["ok"] and by["no_isolated"]["ok"]


def test_good_state_turns_ok(env):
    c, rt = env
    rt.state.set_mode("live")
    rt.hosts_cfg = {"hosts": {"DESK-01": {"ip": "1.2.3.21", "zone": "desk"}}}
    now = rt.clock()
    rt.room_cfg = {"links": ["0-1", "1-2"], "sensing": {"channel": 11}}
    rt.state.set_sensing_fragment({
        "nodes": {str(i): {"online": True, "fw": "0.3.1", "channel": 11} for i in range(4)},
        "links": {k: {"rate_hz": 48} for k in ("0-1", "1-2")},
        "calibration": {"empty_at": now - 60, "zones": []}})
    rt.state.set_agent("DESK-01", connected=True)
    by = get(c)
    for n in ("nodes_online", "channel", "firmware_same", "link_rates", "calibration_fresh", "agent_connected", "mode_live"):
        assert by[n]["ok"], by[n]
    rt.state.set_agent("DESK-01", isolated=True)
    assert not get(c)["no_isolated"]["ok"]


def test_token_example_value(env):
    c, rt = env
    rt.token = "REPLACE_WITH_32_HEX_CHARS"
    assert not get(c)["token"]["ok"]


def test_failing_check_never_raises(env, monkeypatch):
    c, rt = env
    monkeypatch.setattr(httpx, "get", lambda *a, **k: 1 / 0)
    assert not get(c)["portal"]["ok"]


def test_test_lock_needs_token(env):
    c, rt = env
    assert c.get("/api/preflight?test_lock=1").status_code == 401


def test_test_lock_without_agent_fails_gracefully(env):
    c, rt = env
    r = c.get("/api/preflight?test_lock=1", headers={"Authorization": f"Bearer {rt.token}"})
    by = {x["name"]: x for x in r.json()["checks"]}
    assert not by["agent_lock_roundtrip"]["ok"]
    assert list(by)[8] == "agent_lock_roundtrip"
