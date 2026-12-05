import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import portal  # noqa: E402
ANA_PW = "CorpAI-Demo-Ana-1"
BOGDAN_PW = "CorpAI-Demo-Bogdan-1"

BLOCKED = ("Access blocked: physical presence at your workstation could not be verified. "
           "Security has been notified.")


def login(client, user="ana", pw=ANA_PW):
    return client.post("/login", data={"username": user, "password": pw})


def test_login_page(make_client):
    r = make_client().get("/login")
    assert r.status_code == 200
    assert 'name="username"' in r.text and 'name="password"' in r.text


def test_allow_sets_session_cookie(make_client):
    r = login(make_client())
    assert r.status_code == 303
    assert r.headers["location"] == "/chat"
    assert r.headers["x-corpai-decision"] == "allow"
    cookie = r.headers["set-cookie"]
    low = cookie.lower()
    assert "corpai_session=" in cookie and "httponly" in low and "samesite=strict" in low
    assert "max-age=3600" in low and "path=/" in low and "secure" not in low
    value = cookie.split("corpai_session=", 1)[1].split(";", 1)[0]
    assert len(value) >= 43


def test_deny_blocks(make_client, fake_client):
    fake_client.decision = "deny"
    r = login(make_client())
    assert r.status_code == 403
    assert BLOCKED in r.text
    assert "set-cookie" not in r.headers
    assert r.headers["x-corpai-decision"] == "deny"


def test_backend_error_fails_closed(make_client, fake_client):
    fake_client.fail = True
    r = login(make_client())
    assert r.status_code == 403 and BLOCKED in r.text
    assert "set-cookie" not in r.headers and r.headers["x-corpai-decision"] == "deny"


def test_unknown_decision_fails_closed(make_client, fake_client):
    for bad in ({"decision": "banana"}, {}, {"reason": "x"}):
        fake_client.response = bad
        r = login(make_client())
        assert r.status_code == 403, bad


def test_wrong_password(make_client, fake_client):
    r = login(make_client(), pw="nope")
    assert r.status_code == 401
    assert r.headers["x-corpai-decision"] == "bad_password"
    assert "Invalid username or password." in r.text
    assert fake_client.checks == []


def test_attempt_events(make_client, fake_client):
    c = make_client()
    login(c, pw="nope")
    login(c)
    bad, good = fake_client.events
    for ev, ok in ((bad, False), (good, True)):
        assert ev["type"] == "auth.attempt" and ev["source"] == "portal" and ev["layer"] == "digital"
        assert ev["data"] == {"user": "ana", "source_ip": "testclient", "kind": "web", "password_ok": ok}
        assert "id" not in ev and "ts" not in ev
        assert ANA_PW not in str(ev)
    assert bad["severity"] == "low" and good["severity"] == "info"
    assert bad["title"] == "Portal login attempt for ana (wrong password)"


def test_attempt_post_failure_does_not_change_decision(make_client, fake_client):
    fake_client.post_event_fails = True
    assert login(make_client()).status_code == 303
    fake_client.decision = "deny"
    assert login(make_client()).status_code == 403


def test_auth_check_body(make_client, fake_client):
    c = make_client()
    login(c)
    login(c, "bogdan", BOGDAN_PW)
    assert fake_client.checks[0] == {"user": "ana", "source_ip": "testclient", "kind": "web", "host_hint": "DESK-01"}
    assert fake_client.checks[1] == {"user": "bogdan", "source_ip": "testclient", "kind": "web"}


def test_username_case_insensitive(make_client, fake_client):
    assert login(make_client(), "ANA").status_code == 303
    assert fake_client.checks[0]["user"] == "ana"


def test_healthz(make_client):
    r = make_client().get("/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_root_redirects(make_client):
    c = make_client()
    r = c.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    login(c)
    r = c.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/chat"


def test_session_store_ttl():
    t = [100.0]
    store = portal.SessionStore(ttl_s=3600, clock=lambda: t[0])
    sid = store.create("ana")
    assert store.get(sid)["user"] == "ana"
    t[0] += 3599
    assert store.get(sid) is not None
    t[0] += 2
    assert store.get(sid) is None
    assert store.get(None) is None and store.get("nope") is None
    sid2 = store.create("ana")
    store.delete(sid2)
    assert store.get(sid2) is None


def test_create_app_requires_token(monkeypatch):
    monkeypatch.delenv("BVL_TOKEN", raising=False)
    try:
        portal.create_app()
    except RuntimeError as exc:
        assert "BVL_TOKEN missing" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_backend_client_against_fake_backend():
    """The real BackendClient talks to C1.9's fake backend when it is available."""
    import asyncio

    import pytest
    agent_tests = Path(__file__).resolve().parents[2] / "agent" / "tests"
    if not (agent_tests / "fake_backend.py").exists():
        pytest.skip("agent/tests/fake_backend.py (C1.9) not merged yet")
    sys.path.insert(0, str(agent_tests))
    from fake_backend import FakeBackend

    from backend_client import BackendClient
    fb = FakeBackend(token="tok", decision="deny")
    fb.start()
    try:
        client = BackendClient(f"http://127.0.0.1:{fb.port}", "tok")
        asyncio.run(client.post_event({"type": "auth.attempt"}))
        assert asyncio.run(client.auth_check({"user": "ana"}))["decision"] == "deny"
        bad = BackendClient(f"http://127.0.0.1:{fb.port}", "wrong")
        with pytest.raises(Exception):
            asyncio.run(bad.auth_check({"user": "ana"}))
    finally:
        fb.stop()
