import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from bvl.sensing.debug_ws import make_sensing_ws


class FakeEngine:
    def __init__(self, amps):
        self.amps = amps
        self.asked = []

    def debug_amplitudes(self, link):
        self.asked.append(link)
        return self.amps


def client_for(engine):
    app = FastAPI()
    app.add_api_websocket_route("/ws/sensing", make_sensing_ws(engine, now=lambda: 123.5))
    return TestClient(app)


def test_streams_amplitudes():
    engine = FakeEngine([1.0 + i / 1000.0 + 0.00012 for i in range(52)])
    with client_for(engine).websocket_connect("/ws/sensing?link=0-1") as ws:
        msg = ws.receive_json()
        second = ws.receive_json()
    assert set(msg) == {"link", "t", "amps"}
    assert msg["link"] == "0-1"
    assert msg["t"] == 123.5
    assert len(msg["amps"]) == 52
    assert msg["amps"][0] == 1.0
    assert second["link"] == "0-1"
    assert engine.asked[0] == "0-1"


def test_bad_link_closes_4400():
    with client_for(FakeEngine([1.0] * 52)).websocket_connect("/ws/sensing?link=9-9") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4400


def test_missing_link_closes_4400():
    with client_for(FakeEngine([1.0] * 52)).websocket_connect("/ws/sensing") as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4400
