"""Role C review of B's token enforcement (card C6.1, contract §12, §17).

Locks in: every write endpoint and the agent channel require BVL_TOKEN; bad tokens are 401 /
close 4401 and produce system.auth_failure; the token is compared in constant time and is never
returned by an unauthenticated /api GET.
"""

import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

app_mod = pytest.importorskip("app")

TOKEN = "test-token-123"
GOOD = {"Authorization": f"Bearer {TOKEN}"}
BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
WRITE_ENDPOINTS = [
    "/api/events", "/api/ingest/lines",
    "/api/control/arm", "/api/control/disarm", "/api/control/calibrate_empty",
    "/api/control/calibrate_zone", "/api/control/reset_count",
    "/api/control/mode", "/api/control/channel",
    "/api/control/record", "/api/sim/scenario",
]
BAD_HEADERS = [
    {},
    {"Authorization": "Bearer wrong"},
    {"Authorization": "Bearer "},
    {"Authorization": "Basic abc"},
    {"Authorization": TOKEN},  # token without the Bearer scheme
]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN", raising=False)
    (tmp_path / ".env").write_text(f"BVL_TOKEN={TOKEN}\n", encoding="utf-8")
    if (REPO / "dashboard").is_dir():
        shutil.copytree(REPO / "dashboard", tmp_path / "dashboard")
    app = app_mod.create_app(root=tmp_path, start_background=False)
    with TestClient(app) as c:
        yield c


def _require(client, path):
    if client.post(path, json={}, headers=GOOD).status_code in (404, 405):
        pytest.skip(f"not implemented yet: {path}")


@pytest.mark.parametrize("path", WRITE_ENDPOINTS)
def test_write_endpoints_reject_missing_token(client, path):
    _require(client, path)
    assert client.post(path, json={}).status_code == 401


@pytest.mark.parametrize("path", WRITE_ENDPOINTS)
@pytest.mark.parametrize("headers", BAD_HEADERS[1:], ids=["wrong", "empty", "basic", "no-scheme"])
def test_write_endpoints_reject_wrong_token(client, path, headers):
    _require(client, path)
    assert client.post(path, json={}, headers=headers).status_code == 401


@pytest.mark.parametrize("path", WRITE_ENDPOINTS)
def test_correct_token_not_401(client, path):
    _require(client, path)
    status = client.post(path, json={}, headers=GOOD).status_code
    assert status not in (401, 403)


def test_auth_failure_event(client):
    client.post("/api/control/arm", json={}, headers={"Authorization": "Bearer wrong"})
    events = client.get("/api/events", params={"since": 0, "limit": 200}).json()
    if isinstance(events, dict):
        events = events.get("events", [])
    fails = [e for e in events if e.get("type") == "system.auth_failure"]
    assert fails, "no system.auth_failure event after a bad token"
    assert fails[-1]["severity"] == "medium"
    assert fails[-1]["data"]["where"] == "/api/control/arm"
    assert TOKEN not in str(fails)


def test_token_compare_is_constant_time():
    files = [p for p in BACKEND.rglob("*.py") if "tests" not in p.parts and ".venv" not in p.parts]
    text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in files)
    assert "compare_digest" in text
    bad = re.compile(r"token\s*==|==\s*\w*token", re.IGNORECASE)
    offenders = []
    for p in files:
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if ("BVL_TOKEN" in line or "token" in line.lower()) and bad.search(line):
                offenders.append(f"{p.relative_to(BACKEND)}:{n}")
    assert not offenders, f"token compared with == (not constant time): {offenders}"


def test_dashboard_token_not_leaked_by_api_gets(client):
    if (REPO / "dashboard" / "index.html").exists():
        assert client.get("/").status_code == 200  # demo-grade token injection: known limit (C6.3)
    for path in ("/api/state", "/api/health", "/api/events", "/api/csf", "/api/sim/scenarios"):
        r = client.get(path)
        if r.status_code == 404:
            continue
        assert TOKEN not in r.text, f"{path} returns the token"
