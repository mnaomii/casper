import pytest
from fastapi.testclient import TestClient

from app import create_app
from bvl.core.events import make_event


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    return TestClient(create_app(root=tmp_path, start_background=False))


def put(rt, ts, type_, title, **kw):
    ev = make_event(type_, source="test", title=title, clock=lambda: ts, **kw)
    rt.bus.publish(ev)
    return ev["id"]


@pytest.fixture
def scenario(client):
    rt = client.app.state.rt
    a = put(rt, 1000, "badge.swipe", "Swipe", zone="door", host="DESK-01")
    b = put(rt, 1001, "door.open", "Door <script>alert(1)</script>", zone="door", host="DESK-01")
    c = put(rt, 1002, "zone.entered", "Two bodies", zone="door", host="DESK-01")
    alert = put(rt, 1003, "alert.tailgate", "Tailgate", severity="high", host="DESK-01", related=[c, a, b],
                data={"explanation": "x", "response": "locked", "csf": ["RS.AN-03"]})
    lock = put(rt, 1008, "response.lock", "Locked", host="DESK-01", data={"csf": ["RS.CO"]})
    other = put(rt, 1009, "response.lock", "Other lock", host="DESK-02")
    rel = put(rt, 1033, "response.release", "Released", host="DESK-01")
    return client, alert, (a, b, c), lock, other, rel


def test_build(scenario):
    client, alert, ev, lock, other, rel = scenario
    from bvl.core.report import build_report
    r = build_report(client.app.state.rt, alert)
    assert [e["id"] for e in r["detect"]] == [ev[0], ev[1], ev[2], alert]
    assert [e["id"] for e in r["respond"]] == [lock, rel]  # release is also a response.* within 60 s
    assert [e["id"] for e in r["recover"]] == [rel]
    assert [c["id"] for c in r["csf"]] == ["RS.AN-03", "RS.CO"]


def test_html_escapes(scenario):
    client, alert, *_ = scenario
    r = client.get(f"/api/report/{alert}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "<script>" not in r.text and "&lt;script&gt;" in r.text


def test_md(scenario):
    client, alert, *_ = scenario
    r = client.get(f"/api/report/{alert}?format=md")
    assert r.text.startswith("# Incident report:")
    for h in ("## Summary", "## Detect", "## Respond", "## Recover", "## NIST CSF 2.0"):
        assert h in r.text
    assert r.text.index("## Detect") < r.text.index("## Respond") < r.text.index("## Recover")


@pytest.mark.parametrize("bad", ["e_000000000000", "nope", "e_ZZZZZZZZZZZZ"])
def test_unknown_is_404(client, bad):
    assert client.get(f"/api/report/{bad}").status_code == 404


def test_non_alert_is_404(scenario):
    client, _, ev, *_ = scenario
    assert client.get(f"/api/report/{ev[0]}").status_code == 404
