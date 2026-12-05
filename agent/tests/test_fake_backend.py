import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
import pytest  # noqa: E402
from websockets.exceptions import ConnectionClosed  # noqa: E402
from websockets.sync.client import connect  # noqa: E402


def _ws_url(fb):
    return f"ws://127.0.0.1:{fb.port}/ws/agent"


def _http(fb):
    return f"http://127.0.0.1:{fb.port}"


def _hello(ws, token="test-token", host="DESK-01"):
    ws.send(json.dumps({"kind": "hello", "host": host, "token": token,
                        "agent_version": "0.2.0", "capabilities": []}))
    return json.loads(ws.recv(timeout=5))


def _wait_connected(fb, host="DESK-01", timeout=3.0):
    deadline = time.monotonic() + timeout
    while host not in fb.connected_hosts():
        assert time.monotonic() < deadline, "agent never registered"
        time.sleep(0.02)


def test_hello_right_token_gets_welcome(fake_backend):
    with connect(_ws_url(fake_backend)) as ws:
        assert _hello(ws) == {"kind": "welcome"}
    assert fake_backend.received[0]["kind"] == "hello"


def test_hello_wrong_token_closes_4401(fake_backend):
    with connect(_ws_url(fake_backend)) as ws:
        ws.send(json.dumps({"kind": "hello", "host": "DESK-01", "token": "wrong"}))
        with pytest.raises(ConnectionClosed) as exc:
            ws.recv(timeout=5)
    assert exc.value.rcvd.code == 4401
    assert fake_backend.connected_hosts() == []


def test_ping_gets_pong(fake_backend):
    with connect(_ws_url(fake_backend)) as ws:
        _hello(ws)
        ws.send(json.dumps({"kind": "ping"}))
        assert json.loads(ws.recv(timeout=5)) == {"kind": "pong"}


def test_event_over_ws_is_stored(fake_backend):
    with connect(_ws_url(fake_backend)) as ws:
        _hello(ws)
        ev = {"type": "auth.unlock", "title": "t", "data": {"user": "ana"}}
        ws.send(json.dumps({"kind": "event", "event": ev}))
        assert fake_backend.wait_for(lambda m: m.get("kind") == "event") is not None
    assert fake_backend.events == [ev]


def test_send_cmd_arrives_at_agent(fake_backend):
    with connect(_ws_url(fake_backend)) as ws:
        _hello(ws)
        _wait_connected(fake_backend)
        cmd_id = fake_backend.send_cmd("DESK-01", "lock")
        msg = json.loads(ws.recv(timeout=5))
    assert msg == {"kind": "cmd", "cmd": "lock", "args": {}, "cmd_id": cmd_id}
    assert cmd_id.startswith("c_") and len(cmd_id) == 6


def test_send_cmd_unknown_host_raises(fake_backend):
    with pytest.raises(RuntimeError):
        fake_backend.send_cmd("NOPE", "lock")


def test_fake_cmd_route(fake_backend):
    with connect(_ws_url(fake_backend)) as ws:
        _hello(ws)
        _wait_connected(fake_backend)
        r = httpx.post(_http(fake_backend) + "/fake/cmd",
                       json={"host": "DESK-01", "cmd": "isolate", "args": {"probe_ip": "10.0.0.1"}})
        assert r.status_code == 200
        msg = json.loads(ws.recv(timeout=5))
    assert msg["cmd"] == "isolate" and msg["args"] == {"probe_ip": "10.0.0.1"}
    assert msg["cmd_id"] == r.json()["cmd_id"]


def test_auth_check_allow_then_deny(fake_backend):
    base = _http(fake_backend)
    hdr = {"Authorization": "Bearer test-token"}
    body = {"user": "ana", "source_ip": "192.168.43.23", "kind": "web", "host_hint": "DESK-01"}
    r = httpx.post(base + "/api/auth/check", json=body, headers=hdr)
    assert r.status_code == 200
    assert r.json() == {"decision": "allow", "reason": "Login verified by physical presence"}
    assert httpx.post(base + "/fake/decision", json={"decision": "deny"}).status_code == 200
    r = httpx.post(base + "/api/auth/check", json=body, headers=hdr)
    assert r.json() == {"decision": "deny", "reason": "No one is physically at DESK-01"}
    assert fake_backend.auth_checks == [body, body]


def test_auth_check_requires_bearer(fake_backend):
    r = httpx.post(_http(fake_backend) + "/api/auth/check", json={"user": "ana"})
    assert r.status_code == 401
    assert fake_backend.auth_checks == []


def test_api_events_bearer(fake_backend):
    base = _http(fake_backend)
    ev = {"type": "auth.attempt", "data": {"user": "ana"}}
    r = httpx.post(base + "/api/events", json=ev)
    assert r.status_code == 401 and r.json() == {"detail": "unauthorized"}
    assert fake_backend.events == []
    r = httpx.post(base + "/api/events", json=ev, headers={"Authorization": "Bearer test-token"})
    assert r.status_code == 200 and r.json()["id"].startswith("e_fake")
    assert fake_backend.events == [ev]
    assert [x["auth_ok"] for x in fake_backend.rest_log] == [False, True]


def test_fake_log(fake_backend):
    httpx.post(_http(fake_backend) + "/api/events", json={"type": "x"},
               headers={"Authorization": "Bearer test-token"})
    log = httpx.get(_http(fake_backend) + "/fake/log").json()
    assert set(log) == {"received", "events", "auth_checks"}
    assert log["events"] == [{"type": "x"}]


def test_restart_same_port(fake_backend):
    port = fake_backend.port
    fake_backend.stop()
    fake_backend.start()
    assert fake_backend.port == port
    with connect(_ws_url(fake_backend)) as ws:
        assert _hello(ws) == {"kind": "welcome"}


def test_wait_for_timeout(fake_backend):
    t0 = time.monotonic()
    assert fake_backend.wait_for(lambda m: False, timeout=0.2) is None
    assert time.monotonic() - t0 < 1.0
