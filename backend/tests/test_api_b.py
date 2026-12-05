import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import bvl.core.api as api
from app import create_app
from bvl.core.engine import Decision, Rule, RuleEngine

AUTH = {"Authorization": "Bearer t"}
REQ = {"user": "ana", "source_ip": "192.168.43.23", "kind": "web"}
WRITES = ["/api/ingest/lines", "/api/auth/check", "/api/control/arm", "/api/control/disarm",
          "/api/control/calibrate_empty", "/api/control/calibrate_zone", "/api/control/scan_start", "/api/control/scan_stop",
          "/api/control/reset_count",
          "/api/control/channel", "/api/control/record", "/api/radio/aps"]


class DenyAll(Rule):
    name = "deny_all"

    def on_auth_check(self, req, st, ctx):
        return Decision("deny", "No one is physically at the desk")


class FakeSensing:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    async def calibrate_empty(self, seconds):
        if self.fail:
            raise self.fail
        self.calls.append(("empty", seconds))
        return {}

    async def calibrate_zone(self, zone, seconds):
        self.calls.append(("zone", zone, seconds))
        return {}

    def reset_count(self):
        self.calls.append(("reset",))


class FakeIngest:
    def __init__(self):
        self.calls = []

    def feed_line(self, line, origin="live"):
        self.calls.append((line, origin))
        return True

    def broadcast_command(self, line):
        self.calls.append(line)
        return True

    def record(self, action, scenario=None):
        self.calls.append((action, scenario))
        return f"recordings/{scenario}-213045.jsonl" if action == "start" else "recordings/s1-normal-213045.jsonl"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    return TestClient(create_app(root=tmp_path, start_background=False))


@pytest.fixture
def rt(client):
    return client.app.state.rt


def events(client, type_):
    return [e for e in client.get("/api/events").json() if e["type"] == type_]


@pytest.mark.parametrize("path", WRITES)
def test_writes_need_token(client, path):
    assert client.post(path, json={}).status_code == 401
    assert client.post(path, content=b"{bad json", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_auth_check_allow_without_rules(client, rt):
    rt.engine = RuleEngine(rt, [])  # independent of which rules bvl.rules registers
    r = client.post("/api/auth/check", json=REQ, headers=AUTH)
    assert r.json() == {"decision": "allow", "reason": "no rule objected"}


def test_auth_check_deny(client, rt):
    rt.engine = RuleEngine(rt, [DenyAll()])
    r = client.post("/api/auth/check", json={**REQ, "host_hint": "DESK-01"}, headers=AUTH)
    assert r.json() == {"decision": "deny", "reason": "No one is physically at the desk"}
    assert events(client, "response.deny_login")


@pytest.mark.parametrize("body", [{**REQ, "kind": "ssh"}, {"user": "ana"}, {**REQ, "user": 5}, [REQ], "x"])
def test_auth_check_bad_body_422(client, body):
    assert client.post("/api/auth/check", json=body, headers=AUTH).status_code == 422


def test_auth_check_malformed_json_422(client):
    assert client.post("/api/auth/check", content=b"{nope", headers=AUTH).status_code == 422


@pytest.mark.parametrize("engine", [None, object()])
def test_auth_check_fails_closed(client, rt, engine):
    rt.engine = engine
    r = client.post("/api/auth/check", json=REQ, headers=AUTH)
    assert (r.status_code, r.json()) == (200, {"decision": "deny", "reason": "policy engine error"})


def test_arm_disarm(client):
    r = client.post("/api/control/arm", headers=AUTH)
    assert r.json()["armed"] is True and client.get("/api/state").json()["armed"] is True
    ev = events(client, "system.armed")[-1]
    assert (ev["data"], ev["severity"], ev["source"]) == ({"armed": True, "by": "operator"}, "info", "operator")
    assert client.post("/api/control/disarm", headers=AUTH).json()["armed"] is False
    assert client.get("/api/state").json()["armed"] is False
    assert events(client, "system.armed")[-1]["data"]["armed"] is False


def test_ingest_lines(client, rt):
    rt.ingest = FakeIngest()
    r = client.post("/api/ingest/lines", json={"lines": ["a", "b", "c"]}, headers=AUTH)
    assert r.json() == {"accepted": 3}
    assert rt.ingest.calls == [("a", "replay"), ("b", "replay"), ("c", "replay")]
    assert client.post("/api/ingest/lines", json={"lines": "a"}, headers=AUTH).status_code == 422


def test_config_room(client, rt):
    r = client.get("/api/config/room")
    assert (r.status_code, r.json()) == (404, {"detail": "room.yaml missing"})
    (rt.root / "config").mkdir(exist_ok=True)
    (rt.root / "config" / "room.yaml").write_text("zones:\n  desk: {label: Desk}\n")
    assert client.get("/api/config/room").json() == {"zones": {"desk": {"label": "Desk"}}}


def test_csf_fallback(client, monkeypatch):
    assert set(client.get("/api/csf").json()) == {"functions", "categories", "subcategories"}
    monkeypatch.setattr(api, "csf", None)
    body = client.get("/api/csf").json()
    assert body["functions"]["DE"] == "Detect" and body["categories"] == {} and body["subcategories"] == {}


def test_csf_coverage(client):
    r = client.get("/api/csf/coverage")
    assert r.status_code == 200 and r.json()["rows"] and "functions" in r.json()


def test_radio_aps(client):
    ap = {"ssid": "Lab", "bssid_hash": "ab12", "known": True, "channel": 6}
    assert client.post("/api/radio/aps", json={"aps": [ap]}, headers=AUTH).json() == {"ok": True}
    assert client.get("/api/state").json()["radio"]["aps"] == [ap]
    assert client.post("/api/radio/aps", json={"aps": {"x": 1}}, headers=AUTH).status_code == 422


def test_calibrate_without_sensing_503(client, rt):
    rt.sensing = None
    for path, body in (("/api/control/calibrate_empty", {"seconds": 30}),
                       ("/api/control/calibrate_zone", {"zone": "desk", "seconds": 20})):
        r = client.post(path, json=body, headers=AUTH)
        assert (r.status_code, r.json()) == (503, {"detail": "sensing not available"})


def test_calibrate_runs_in_background(client, rt):
    rt.sensing = FakeSensing()
    assert client.post("/api/control/calibrate_empty", json={"seconds": 30}, headers=AUTH).json() == {"ok": True}
    assert client.post("/api/control/calibrate_zone", json={"zone": "desk"}, headers=AUTH).json() == {"ok": True}
    assert rt.sensing.calls == [("empty", 30), ("zone", "desk", 20)]
    assert client.post("/api/control/calibrate_empty", json={"seconds": 0}, headers=AUTH).status_code == 422
    assert client.post("/api/control/calibrate_empty", json={"seconds": "30"}, headers=AUTH).status_code == 422


@pytest.mark.parametrize("fail,code", [(RuntimeError("calibration already running"), 409), (ValueError("bad"), 422)])
def test_calibrate_start_error_is_reported(client, rt, fail, code):
    rt.sensing = FakeSensing(fail)
    r = client.post("/api/control/calibrate_empty", json={"seconds": 5}, headers=AUTH)
    assert (r.status_code, r.json()) == (code, {"detail": str(fail)})


def test_reset_count(client, rt):
    rt.sensing = FakeSensing()
    rt.state.set_mode("sim")
    rt.state._sim_occupancy = 3
    r = client.post("/api/control/reset_count", headers=AUTH)
    assert r.json()["occupancy"] == 0 and rt.sensing.calls == [("reset",)]


def test_channel(client, rt):
    rt.ingest.pipeline = None  # no serial path -> 503
    assert client.post("/api/control/channel", json={"channel": 6}, headers=AUTH).status_code == 503
    rt.ingest = FakeIngest()
    assert client.post("/api/control/channel", json={"channel": 6}, headers=AUTH).json() == {"ok": True}
    assert rt.ingest.calls == ["CH 6"]
    for bad in (0, 14, "6"):
        assert client.post("/api/control/channel", json={"channel": bad}, headers=AUTH).status_code == 422


def test_record(client, rt):
    rt.ingest.pipeline = None  # A6.1 recorder missing -> 503
    r = client.post("/api/control/record", json={"action": "start", "scenario": "s1-normal"}, headers=AUTH)
    assert (r.status_code, r.json()) == (503, {"detail": "recorder not available"})
    rt.ingest = FakeIngest()
    r = client.post("/api/control/record", json={"action": "start", "scenario": "s1-normal"}, headers=AUTH)
    assert r.json() == {"ok": True, "file": "recordings/s1-normal-213045.jsonl"}
    assert client.post("/api/control/record", json={"action": "stop"}, headers=AUTH).json()["ok"] is True
    for bad in ({"action": "start", "scenario": "../etc"}, {"action": "start", "scenario": "S1"},
                {"action": "start", "scenario": "a" * 41}, {"action": "start"}, {"action": "pause"},
                {"action": "start", "scenario": "s1\n"}):
        assert client.post("/api/control/record", json=bad, headers=AUTH).status_code == 422, bad
    assert rt.ingest.calls == [("start", "s1-normal"), ("stop", None)]


def test_ws_sensing_mounted(client):
    with client.websocket_connect("/ws/sensing?link=9-9") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4400
