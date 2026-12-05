import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import create_app
from bvl.core.agents import AgentHub

AUTH = {"Authorization": "Bearer test-token"}
HELLO = {"kind": "hello", "host": "DESK-01", "token": "test-token", "agent_version": "0.2.0", "capabilities": ["lock"]}


@pytest.fixture
def env(tmp_path):
    app = create_app(root=tmp_path, start_background=False)
    rt = app.state.rt
    rt.hub = AgentHub(rt, cmd_timeout_s=0.2)
    with TestClient(app) as c:
        yield c, rt


def events(rt, type_):
    return [e for e in rt.bus.since(0, 1000) if e["type"] == type_]


def wait_for(rt, type_, n=1):
    for _ in range(100):
        if len(events(rt, type_)) >= n:
            return events(rt, type_)
        time.sleep(0.02)
    raise AssertionError(f"no {type_} event")


def connect(c):
    ws = c.websocket_connect("/ws/agent")
    s = ws.__enter__()
    s.send_json(HELLO)
    assert s.receive_json() == {"kind": "welcome"}
    return ws, s


def test_bad_token_closes_4401(env):
    c, rt = env
    with c.websocket_connect("/ws/agent") as ws:
        ws.send_json({**HELLO, "token": "nope"})
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
    assert e.value.code == 4401
    assert events(rt, "system.auth_failure")
    assert rt.hub.connected_hosts() == []


@pytest.mark.parametrize("first", [["hello"], "hello", 7])
def test_non_object_hello_closes_4401(env, first):
    c, rt = env
    with c.websocket_connect("/ws/agent") as ws:
        ws.send_json(first)
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
    assert e.value.code == 4401
    assert events(rt, "system.auth_failure")


def test_hello_welcome_and_disconnect(env):
    c, rt = env
    ws, _ = connect(c)
    assert rt.state.agents["DESK-01"]["connected"] is True
    assert rt.hub.connected_hosts() == ["DESK-01"]
    assert events(rt, "system.agent")[0]["data"] == {"host": "DESK-01", "connected": True}
    ws.__exit__(None, None, None)
    wait_for(rt, "system.agent", 2)
    assert rt.state.agents["DESK-01"]["connected"] is False


def test_lock_roundtrip(env):
    c, rt = env
    ws, s = connect(c)
    r = c.post("/api/control/lock", headers=AUTH, json={"host": "DESK-01"})
    cmd_id = r.json()["cmd_id"]
    assert cmd_id.startswith("c_") and len(cmd_id) == 6
    msg = s.receive_json()
    assert msg["kind"] == "cmd" and msg["cmd"] == "lock" and msg["cmd_id"] == cmd_id
    s.send_json({"kind": "cmd_result", "cmd_id": cmd_id, "ok": True, "detail": "locked"})
    ev = wait_for(rt, "response.lock")[0]
    assert ev["data"]["csf"] == ["RS.MI-01"] and ev["title"] == "Locked DESK-01" and ev["host"] == "DESK-01"
    assert rt.state.agents["DESK-01"]["locked"] is True
    ws.__exit__(None, None, None)


def test_release_sends_operator(env):
    c, rt = env
    ws, s = connect(c)
    c.post("/api/control/release", headers=AUTH, json={"host": "DESK-01"})
    msg = s.receive_json()
    assert msg["cmd"] == "release" and msg["args"] == {"by": "operator"}
    s.send_json({"kind": "cmd_result", "cmd_id": msg["cmd_id"], "ok": True, "detail": ""})
    ev = wait_for(rt, "response.release")[0]
    assert ev["data"]["by"] == "operator" and ev["data"]["csf"] == ["RC.RP"]
    ws.__exit__(None, None, None)


def test_no_reply_times_out(env):
    c, rt = env
    ws, s = connect(c)
    c.post("/api/control/lock", headers=AUTH, json={"host": "DESK-01"})
    ev = wait_for(rt, "response.failed")[0]
    assert ev["severity"] == "medium" and "no cmd_result" in ev["data"]["error"]
    ws.__exit__(None, None, None)


def test_lock_without_agent_fails_immediately(env):
    c, rt = env
    r = c.post("/api/control/lock", headers=AUTH, json={"host": "DESK-01"})
    assert r.json()["cmd_id"].startswith("c_")
    assert events(rt, "response.failed")[0]["data"]["error"] == "agent not connected"


def test_control_needs_token_and_host(env):
    c, rt = env
    assert c.post("/api/control/lock", json={"host": "DESK-01"}).status_code == 401
    assert c.post("/api/control/release", headers={"Authorization": "Bearer x"}, json={"host": "D"}).status_code == 401
    assert c.post("/api/control/lock", headers=AUTH, json={}).status_code == 422
    assert events(rt, "system.auth_failure")


def test_agent_event_source_forced(env):
    c, rt = env
    ws, s = connect(c)
    s.send_json({"kind": "event", "event": {"type": "auth.unlock", "source": "spoof", "title": "Unlock", "host": "X"}})
    s.send_json({"kind": "event", "event": {"type": "bad"}})  # dropped
    ev = wait_for(rt, "auth.unlock")[0]
    assert ev["source"] == "agent:DESK-01" and ev["host"] == "DESK-01"
    s.send_json({"kind": "ping"})
    assert s.receive_json() == {"kind": "pong"}
    ws.__exit__(None, None, None)


def test_failsafe_release_clears_isolation(env):
    c, rt = env
    ws, s = connect(c)
    c.post("/api/control/lock", headers=AUTH, json={"host": "DESK-01"})
    s.receive_json()
    rt.state.set_agent("DESK-01", isolated=True, suspended_pids=[7])
    s.send_json({"kind": "event", "event": {"type": "response.release", "source": "agent", "title": "Auto release",
                                            "data": {"by": "failsafe", "cmd_id": None}}})
    wait_for(rt, "response.release")
    a = rt.state.agents["DESK-01"]
    assert a["isolated"] is False and a["suspended_pids"] == []
    ws.__exit__(None, None, None)


def test_second_connection_replaces_first(env):
    c, rt = env
    ws1, s1 = connect(c)
    ws2, s2 = connect(c)
    with pytest.raises(WebSocketDisconnect) as e:
        s1.receive_json()
    assert e.value.code == 1000
    assert rt.state.agents["DESK-01"]["connected"] is True
    ws2.__exit__(None, None, None)
    ws1.__exit__(None, None, None)
