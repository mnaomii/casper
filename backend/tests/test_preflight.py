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
    rt.room_cfg = {"nodes": {i: {} for i in range(4)}, "links": ["0-1", "1-2"], "sensing": {"channel": 11}}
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


TWO_BOARD = ["0-1", "2-3", "0-3", "0-2", "1-3"]


def two_board(rt, rates):
    """2 ESP32 (0, 3) + 2 ext transmitters (1, 2), as in A1.14's room.yaml."""
    rt.room_cfg = {"nodes": {i: {} for i in range(4)}, "links": TWO_BOARD, "sensing": {"channel": 6}}
    esp = {"online": True, "fw": "0.4.0", "channel": 6, "kind": "esp32"}
    ext = {"online": True, "fw": None, "channel": None, "kind": "ext"}
    rt.state.set_sensing_fragment({
        "nodes": {"0": esp, "1": ext, "2": ext, "3": dict(esp)},
        "links": {k: {"rate_hz": r} for k, r in zip(TWO_BOARD, rates)},
        "calibration": {"empty_at": None, "zones": []}})


def test_two_board_layout_all_green(env):
    c, rt = env
    two_board(rt, [7, 1.5, 35, 6, 4])
    by = get(c)
    for n in ("nodes_online", "channel", "firmware_same", "link_rates"):
        assert by[n]["ok"], by[n]
    assert by["nodes_online"]["detail"] == "4/4 online"


@pytest.mark.parametrize("rates, ok, named", [
    ([0.5, 1.5, 35, 6, 4], False, "0-1 0.5 Hz"),  # ext link too slow
    ([7, 1.5, 25, 6, 4], True, None),             # ESP-NOW at 25 Hz is fine
    ([7, 1.5, 15, 6, 4], False, "0-3 15 Hz"),     # ESP-NOW below 20 Hz
])
def test_two_board_link_rates(env, rates, ok, named):
    c, rt = env
    two_board(rt, rates)
    r = get(c)["link_rates"]
    assert r["ok"] is ok, r
    if named:
        assert r["detail"].startswith(f"low: {named} ("), r  # only the failing link is named


def test_nodes_online_counts_room_yaml(env):
    c, rt = env
    two_board(rt, [7, 1.5, 35, 6, 4])
    rt.room_cfg["nodes"][4] = {}
    assert get(c)["nodes_online"] == {"name": "nodes_online", "ok": False, "detail": "4/5 online"}


def test_missing_kind_means_esp32(env):
    c, rt = env
    rt.room_cfg = {"nodes": {0: {}, 1: {}}, "links": ["0-1"], "sensing": {"channel": 11}}
    rt.state.set_sensing_fragment({
        "nodes": {"0": {"online": True, "fw": "0.3.1", "channel": 11}, "1": {"online": True, "fw": None, "channel": 11}},
        "links": {"0-1": {"rate_hz": 5}}, "calibration": {"empty_at": None, "zones": []}})
    by = get(c)
    assert not by["firmware_same"]["ok"] and not by["link_rates"]["ok"]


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
