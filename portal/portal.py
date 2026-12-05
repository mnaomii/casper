r"""CorpAI portal: presence-gated login (card C2.2, contract §12.1, §17).

Run on the SOC laptop:

    .venv\Scripts\python.exe -m uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100

Login flow: password check -> ``auth.attempt`` event -> ``POST /api/auth/check`` (is a body at
the user's desk?) -> session only on an explicit ``allow``. Anything else is a 403 (fail closed).
"""

from __future__ import annotations

import logging
import os
import secrets
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from fastapi import FastAPI, Form, Request  # noqa: E402
from fastapi.responses import RedirectResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.templating import Jinja2Templates  # noqa: E402

import users as users_mod  # noqa: E402
from backend_client import BackendClient  # noqa: E402

log = logging.getLogger("portal")

REPO_ROOT = _HERE.parent
DEFAULT_USERS_PATH = REPO_ROOT / "config" / "portal_users.yaml"
COOKIE_NAME = "corpai_session"
SESSION_TTL_S = 3600
DECISION_HEADER = "X-CorpAI-Decision"
BLOCKED_TEXT = ("Access blocked: physical presence at your workstation could not be verified. "
                "Security has been notified.")
BAD_PASSWORD_TEXT = "Invalid username or password."

templates = Jinja2Templates(directory=str(_HERE / "templates"))


def load_env(repo_root: Path) -> None:
    """Same behaviour as desk_agent.load_env: <repo_root>/.env KEY=VALUE into os.environ (setdefault)."""
    env_path = Path(repo_root) / ".env"
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


class SessionStore:
    """Server-side sessions; the cookie only carries a random id."""

    def __init__(self, ttl_s: int = SESSION_TTL_S, clock=time.time) -> None:
        self.ttl_s = ttl_s
        self._clock = clock
        self._sessions: dict[str, dict] = {}

    def create(self, user: str) -> str:
        sid = secrets.token_urlsafe(32)
        now = self._clock()
        self._sessions[sid] = {"user": user, "created": now, "expires": now + self.ttl_s}
        return sid

    def get(self, sid: str | None) -> dict | None:
        if not sid:
            return None
        sess = self._sessions.get(sid)
        if sess is None:
            return None
        if self._clock() >= sess["expires"]:
            self._sessions.pop(sid, None)
            return None
        return sess

    def delete(self, sid: str) -> None:
        self._sessions.pop(sid, None)


def current_user(request: Request) -> str | None:
    sess = request.app.state.sessions.get(request.cookies.get(COOKIE_NAME))
    return sess["user"] if sess else None


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def create_app(users_path: str | Path | None = None, backend=None, clock=time.time) -> FastAPI:
    if backend is None:
        token = os.environ.get("BVL_TOKEN")
        if not token:
            raise RuntimeError("BVL_TOKEN missing (set it in .env)")
        backend = BackendClient(os.environ.get("BVL_BACKEND_URL", "http://127.0.0.1:8000"), token)

    app = FastAPI(title="CorpAI Assistant", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.users = users_mod.load_users(users_path or DEFAULT_USERS_PATH)
    app.state.backend = backend
    app.state.sessions = SessionStore(clock=clock)
    app.mount("/static", StaticFiles(directory=str(_HERE / "static")), name="static")

    @app.get("/healthz")
    async def healthz():
        return {"ok": True}

    @app.get("/")
    async def root(request: Request):
        target = "/chat" if current_user(request) else "/login"
        return RedirectResponse(target, status_code=303)

    @app.get("/login")
    async def login_page(request: Request):
        return templates.TemplateResponse(request, "login.html", {"message": None})

    @app.post("/login")
    async def login(request: Request, username: str = Form(""), password: str = Form("")):
        ip = _client_ip(request)
        user = username.strip().lower()
        ok = users_mod.authenticate(request.app.state.users, user, password)
        await _post_attempt(request.app.state.backend, user, ip, ok)
        if not ok:
            log.info("login user=%s ip=%s decision=bad_password", user[:40], ip)
            return templates.TemplateResponse(
                request, "login.html", {"message": BAD_PASSWORD_TEXT},
                status_code=401, headers={DECISION_HEADER: "bad_password"})
        return await _presence_gate(request, user, ip)

    async def _presence_gate(request: Request, user: str, ip: str):
        entry = request.app.state.users.get(user) or {}
        req = {"user": user, "source_ip": ip, "kind": "web"}
        if entry.get("host"):
            req["host_hint"] = entry["host"]
        try:
            res = await request.app.state.backend.auth_check(req)
            allowed = isinstance(res, dict) and res.get("decision") == "allow"
            reason = res.get("reason") if isinstance(res, dict) else None
        except Exception as exc:  # noqa: BLE001 (fail closed on ANY backend problem)
            allowed, reason = False, f"backend error: {type(exc).__name__}"
        if not allowed:
            log.info("login user=%s ip=%s decision=deny reason=%s", user, ip, reason)
            return templates.TemplateResponse(
                request, "blocked.html", {"message": BLOCKED_TEXT},
                status_code=403, headers={DECISION_HEADER: "deny"})
        sid = request.app.state.sessions.create(user)
        log.info("login user=%s ip=%s decision=allow", user, ip)
        resp = RedirectResponse("/chat", status_code=303)
        resp.headers[DECISION_HEADER] = "allow"
        resp.set_cookie(COOKIE_NAME, sid, max_age=SESSION_TTL_S, path="/", httponly=True, samesite="strict")
        return resp

    return app


async def _post_attempt(backend, user: str, ip: str, ok: bool) -> None:
    shown = user[:40] or "?"
    event = {
        "type": "auth.attempt",
        "layer": "digital",
        "severity": "info" if ok else "low",
        "source": "portal",
        "title": f"Portal login attempt for {shown} ({'ok' if ok else 'wrong password'})",
        "data": {"user": user, "source_ip": ip, "kind": "web", "password_ok": bool(ok)},
    }
    try:
        await backend.post_event(event)
    except Exception as exc:  # noqa: BLE001 (logging must never block the login flow)
        log.warning("could not post auth.attempt to backend: %s: %s", type(exc).__name__, exc)


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
load_env(REPO_ROOT)
app = create_app()
