import os
import sys
from pathlib import Path

import pytest

PORTAL = Path(__file__).resolve().parents[1]
REPO = PORTAL.parent
if str(PORTAL) not in sys.path:
    sys.path.insert(0, str(PORTAL))
os.environ.setdefault("BVL_TOKEN", "test-token")  # portal.py builds `app` at import time

USERS_YAML = REPO / "config" / "portal_users.yaml"
ANA_PW = "CorpAI-Demo-Ana-1"
BOGDAN_PW = "CorpAI-Demo-Bogdan-1"


class FakeBackendClient:
    """Stands in for portal.backend_client.BackendClient."""

    def __init__(self, decision="allow"):
        self.events: list = []
        self.checks: list = []
        self.decision = decision
        self.fail = False
        self.post_event_fails = False
        self.response = None  # if set, returned as-is by auth_check

    async def post_event(self, event: dict) -> None:
        if self.post_event_fails:
            raise RuntimeError("backend down (fake)")
        self.events.append(event)

    async def auth_check(self, req: dict) -> dict:
        self.checks.append(req)
        if self.fail:
            raise RuntimeError("backend down (fake)")
        if self.response is not None:
            return self.response
        return {"decision": self.decision, "reason": "fake"}


@pytest.fixture
def fake_client():
    return FakeBackendClient()


@pytest.fixture
def make_client(fake_client):
    from fastapi.testclient import TestClient

    import portal

    def _make(clock=None, **kw):
        kwargs = {"users_path": USERS_YAML, "backend": fake_client}
        if clock is not None:
            kwargs["clock"] = clock
        kwargs.update(kw)
        app = portal.create_app(**kwargs)
        return TestClient(app, follow_redirects=False)

    return _make
