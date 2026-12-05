import pytest
from fastapi.testclient import TestClient

from app import create_app

EV = {"type": "zone.enter", "source": "sensing", "title": "Movement in Desk zone", "zone": "desk",
      "data": {"confidence": 0.82}}
AUTH = {"Authorization": "Bearer t"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    (tmp_path / "dashboard").mkdir()
    (tmp_path / "dashboard" / "index.html").write_text("<!--BVL_TOKEN_SCRIPT-->")
    return TestClient(create_app(root=tmp_path, start_background=False))


def test_no_token_401_and_auth_failure_event(client):
    for _ in range(2):
        r = client.post("/api/events", json={})
        assert (r.status_code, r.json()) == (401, {"detail": "unauthorized"})
    bad = client.post("/api/events", json=EV, headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401
    evs = [e for e in client.get("/api/events").json() if e["type"] == "system.auth_failure"]
    assert len(evs) == 1  # rate limited per (where, client)
    assert evs[0]["severity"] == "medium" and evs[0]["data"]["where"] == "/api/events"


def test_post_then_list(client):
    r = client.post("/api/events", json=EV, headers=AUTH)
    assert r.status_code == 200
    evs = client.get("/api/events?since=0&limit=5").json()
    assert [(e["id"], e["layer"]) for e in evs] == [(r.json()["id"], "physical")]


def test_invalid_event_422(client):
    r = client.post("/api/events", json={"type": "nodot", "source": "s", "title": "x"}, headers=AUTH)
    assert r.status_code == 422 and "dotted" in r.json()["detail"]


def test_index_injects_token(client):
    for path in ("/", "/index.html"):
        assert 'window.BVL_TOKEN="t"' in client.get(path).text


def test_health_state(client):
    assert client.get("/api/health").json()["ok"] is True
    assert client.get("/api/state").status_code == 200


def test_ws_ui(client):
    with client.websocket_connect("/ws/ui") as ws:
        assert ws.receive_json()["kind"] == "hello"
        assert ws.receive_json()["kind"] == "state"
        client.post("/api/events", json=EV, headers=AUTH)
        assert ws.receive_json()["kind"] == "event"
