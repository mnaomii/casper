"""REST + /ws/ui routes (contract §12), part a."""
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse

from bvl.core.security import report_auth_failure, token_ok

MARKER = "<!--BVL_TOKEN_SCRIPT-->"


def build_router(rt) -> APIRouter:
    router = APIRouter()

    def require_token(request: Request) -> None:
        scheme, _, tok = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token_ok(tok.strip(), rt.token):
            report_auth_failure(rt, request.url.path, request.client.host if request.client else "?")
            raise HTTPException(401, "unauthorized")

    @router.get("/api/health")
    def health():
        return {"ok": True, "mode": rt.state.mode}

    @router.post("/api/events", dependencies=[Depends(require_token)])
    async def post_event(request: Request):
        try:
            raw = await request.json()
            if not isinstance(raw, dict):
                raise ValueError("body must be a JSON object")
            return {"id": rt.emit(raw)["id"]}
        except ValueError as e:  # includes JSON decode errors
            return JSONResponse({"detail": str(e)}, status_code=422)

    @router.get("/api/events")
    def list_events(since: float = 0, limit: int = 200):
        return rt.bus.since(since, max(0, min(limit, 1000)))

    @router.get("/api/state")
    def state():
        return rt.state.snapshot()

    @router.websocket("/ws/ui")
    async def ws_ui(ws: WebSocket):
        await ws.accept()
        q = rt.bus.subscribe_ui()
        try:
            await ws.send_json({"kind": "hello", "mode": rt.state.mode, "server_time": rt.clock()})
            await ws.send_json({"kind": "state", "state": rt.state.snapshot()})
            while True:
                await ws.send_json(await q.get())
        except WebSocketDisconnect:
            pass
        finally:
            rt.bus.unsubscribe_ui(q)

    async def control(request: Request, cmd: str, args: dict | None = None):
        try:
            host = (await request.json())["host"]
            if not isinstance(host, str) or not host:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"detail": "host required"}, status_code=422)
        return {"cmd_id": rt.hub.send_command(host, cmd, args, reason="api")}

    @router.post("/api/control/lock", dependencies=[Depends(require_token)])
    async def control_lock(request: Request):
        return await control(request, "lock")

    @router.post("/api/control/release", dependencies=[Depends(require_token)])
    async def control_release(request: Request):
        return await control(request, "release", {"by": "operator"})

    @router.websocket("/ws/agent")
    async def ws_agent(ws: WebSocket):
        await rt.hub.handle_ws(ws)

    @router.get("/", response_class=HTMLResponse)
    @router.get("/index.html", response_class=HTMLResponse)
    def index():
        html = (rt.root / "dashboard" / "index.html").read_text(encoding="utf-8")
        return html.replace(MARKER, f'<script>window.BVL_TOKEN="{rt.token}";</script>')

    return router
