from fastapi.testclient import TestClient

from app import create_app

AUTH = {"Authorization": "Bearer t"}
ALERT = {"type": "alert.tailgate", "severity": "high", "source": "test", "title": "Tailgating at the door",
         "data": {"explanation": "One badge, two people.", "response": "alert only", "csf": ["DE.CM-02"]}}


def make_client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN", raising=False)
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    return TestClient(create_app(root=tmp_path, start_background=False))


def next_event(ws):
    while True:
        msg = ws.receive_json()
        if msg["kind"] == "event":
            return msg["event"]


def test_ack_is_shared_replayed_and_audited(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    with client.websocket_connect("/ws/ui") as a, client.websocket_connect("/ws/ui") as b:
        alert_id = client.post("/api/events", json=ALERT, headers=AUTH).json()["id"]
        assert next_event(a)["id"] == alert_id and next_event(b)["id"] == alert_id

        r = client.post("/api/events", headers=AUTH, json={
            "type": "response.ack", "source": "dashboard", "title": "Alert acknowledged", "related": [alert_id]})
        assert r.status_code == 200, r.text
        ack_id = r.json()["id"]

        # analyst A and analyst B both see the ack, filed under the response layer
        for ws in (a, b):
            ev = next_event(ws)
            assert (ev["id"], ev["type"], ev["layer"], ev["related"]) == (ack_id, "response.ack", "response", [alert_id])

    # a reload replays it
    replay = client.get("/api/events?since=0&limit=200").json()
    acks = [e for e in replay if e["type"] == "response.ack"]
    assert [e["related"] for e in acks] == [[alert_id]]
    # the ack did not make the rules raise anything new
    assert [e["type"] for e in replay if e["type"].startswith("alert.")] == ["alert.tailgate"]
    # and the hash chain still verifies with the ack in it
    audit = client.get("/api/audit/verify").json()
    assert audit["ok"] is True, audit


def test_ack_needs_the_token(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    r = client.post("/api/events", json={"type": "response.ack", "source": "dashboard", "title": "x", "related": []})
    assert r.status_code == 401
