"""B2.23: POST /api/control/reset_demo (demo menu on the badge page)."""
import pytest
from fastapi.testclient import TestClient

from app import create_app
from bvl.core.events import make_event

AUTH = {"Authorization": "Bearer t"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN", raising=False)
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    return TestClient(create_app(root=tmp_path, start_background=False))


def put(rt, ts, type_, title, **kw):
    ev = make_event(type_, source="test", title=title, clock=lambda: ts, **kw)
    rt.bus.publish(ev)
    return ev["id"]


def alert(rt, ts, title):
    return put(rt, ts, "alert.ghost", title, severity="high", zone="door",
               data={"explanation": "x", "response": "alert only", "csf": ["DE.CM-02"]})


def test_reset_demo_acks_open_alerts_and_forgets_the_badge(client):
    rt = client.app.state.rt
    a1, a2, a3 = alert(rt, 1000, "A"), alert(rt, 1001, "B"), alert(rt, 1002, "C")
    put(rt, 1003, "response.ack", "Acknowledged: A", related=[a1])
    rt.state.last_badge = {"ts": 999, "holder": "Ana", "authorized": True}
    before = len(rt.bus.since(0, 10**6))

    r = client.post("/api/control/reset_demo", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["acknowledged"] == 2 and body["occupancy"] == 0
    assert rt.state.last_badge is None
    events = rt.bus.since(0, 10**6)
    assert len(events) == before + 2                                       # nothing deleted, two events added
    ack = [e for e in events if e["type"] == "response.ack" and e["source"] == "demo"]
    assert len(ack) == 1 and sorted(ack[0]["related"]) == sorted([a2, a3])
    assert any(e["type"] == "response.demo_reset" for e in events)

    again = client.post("/api/control/reset_demo", headers=AUTH).json()   # nothing open now
    assert again["acknowledged"] == 0


def test_reset_demo_needs_the_token(client):
    assert client.post("/api/control/reset_demo").status_code == 401
