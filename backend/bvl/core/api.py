"""REST + WebSocket routes (contract §12): part a, B1.6 agent control, part b."""
import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bvl import badge_emu
from bvl.core.config import load_yaml
from bvl.core.engine import ENGINE_ERROR
from bvl.core.events import make_event
from bvl.core.recorder import verify_file
from bvl.core.preflight import run_preflight
from bvl.core.sim import SCENARIOS, run_scenario, scenario_duration
from bvl.core import track_report
from bvl.core.report import CSS as REPORT_CSS, FOOTER as REPORT_FOOTER, build_report, render_csv, render_html, render_md
from bvl.core.security import report_auth_failure, token_ok
from bvl.csf_coverage import as_coverage_dict

try:
    from bvl import csf
except ImportError:  # D6.2 not merged yet: /api/csf serves the fallback below
    csf = None

log = logging.getLogger("bvl")

MARKER = "<!--BVL_TOKEN_SCRIPT-->"
CSF_FALLBACK = {"functions": {"GV": "Govern", "ID": "Identify", "PR": "Protect", "DE": "Detect", "RS": "Respond",
                              "RC": "Recover"}, "categories": {}, "subcategories": {}}


class _Body(BaseModel):
    model_config = ConfigDict(strict=True)  # no silent coercion at the trust boundary ("6" is not a channel)


class AuthReq(_Body):
    user: str
    source_ip: str
    kind: Literal["web", "api", "windows"]
    host_hint: str | None = None


class IngestReq(_Body):
    lines: list[str]
    origin: str = "replay"


class CalibrateEmptyReq(_Body):
    seconds: int = Field(30, ge=1, le=300)


class CalibrateZoneReq(_Body):
    zone: str = Field(min_length=1)
    seconds: int = Field(20, ge=1, le=300)


class ScanStartReq(_Body):
    label: str


class ChannelReq(_Body):
    channel: int = Field(ge=1, le=13)


class RecordReq(_Body):
    action: Literal["start", "stop"]
    scenario: str | None = Field(None, pattern=r"^[a-z0-9-]{1,40}$")


class ApsReq(_Body):
    aps: list[dict]


class ScenarioReq(_Body):
    name: str


class BadgeTapReq(_Body):
    card: str = Field(min_length=1, max_length=40)


class ModeReq(_Body):
    mode: Literal["live", "replay", "sim"]
    file: str | None = None


async def parse(request: Request, model: type[_Body]) -> _Body:
    """Validate a JSON body after the token check (a dependency), so unauthenticated callers always get 401."""
    try:
        return model.model_validate_json(await request.body() or b"{}")
    except ValidationError as e:  # also covers malformed JSON; never echo the input back
        raise HTTPException(422, e.errors(include_url=False, include_input=False, include_context=False))


def build_router(rt) -> APIRouter:
    router = APIRouter()

    def require_token(request: Request) -> None:
        scheme, _, tok = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token_ok(tok.strip(), rt.token):
            report_auth_failure(rt, request.url.path, request.client.host if request.client else "?")
            raise HTTPException(401, "unauthorized")

    @router.get("/api/health")
    def health():
        return {"ok": True, "mode": rt.state.mode, "rules_loaded": [r.name for r in rt.engine.rules]}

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

    @router.get("/api/preflight")
    async def preflight(request: Request, test_lock: int = 0):
        if test_lock:
            require_token(request)  # a real lock needs the token
        return {"checks": await run_preflight(rt, bool(test_lock))}

    @router.websocket("/ws/agent")
    async def ws_agent(ws: WebSocket):
        await rt.hub.handle_ws(ws)

    @router.post("/api/ingest/lines", dependencies=[Depends(require_token)])
    async def ingest_lines(request: Request):
        body = await parse(request, IngestReq)
        return {"accepted": sum(1 for line in body.lines if rt.ingest.feed_line(line, origin=body.origin))}

    @router.post("/api/auth/check", dependencies=[Depends(require_token)])
    async def auth_check(request: Request):
        req = (await parse(request, AuthReq)).model_dump(exclude_none=True)
        try:
            return await rt.engine.auth_check(req)
        except Exception:  # engine missing or broken: fail closed (§13.3)
            log.exception("auth check failed closed")
            return dict(ENGINE_ERROR)

    def set_armed(armed: bool) -> dict:
        rt.bus.publish(make_event("system.armed", source="operator", title="Armed" if armed else "Disarmed",
                                  data={"armed": armed, "by": "operator"}, clock=rt.clock))
        return rt.state.snapshot()

    @router.post("/api/control/arm", dependencies=[Depends(require_token)])
    async def control_arm():
        return set_armed(True)

    @router.post("/api/control/disarm", dependencies=[Depends(require_token)])
    async def control_disarm():
        return set_armed(False)

    calibrations: set[asyncio.Task] = set()  # strong refs: the loop keeps only weak ones

    def calibration_done(task: asyncio.Task) -> None:
        calibrations.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.warning("calibration failed: %s", task.exception())

    async def calibrate(start):
        if rt.sensing is None:
            return JSONResponse({"detail": "sensing not available"}, status_code=503)
        task = asyncio.create_task(start(rt.sensing))
        await asyncio.sleep(0)  # let it reach its first await: A's begin_* checks raise right away
        if task.done() and task.exception() is not None:
            e = task.exception()
            return JSONResponse({"detail": str(e)}, status_code=422 if isinstance(e, ValueError) else 409)
        calibrations.add(task)
        task.add_done_callback(calibration_done)
        return {"ok": True}

    @router.post("/api/control/calibrate_empty", dependencies=[Depends(require_token)])
    async def calibrate_empty(request: Request):
        body = await parse(request, CalibrateEmptyReq)
        return await calibrate(lambda s: s.calibrate_empty(body.seconds))

    @router.post("/api/control/calibrate_zone", dependencies=[Depends(require_token)])
    async def calibrate_zone(request: Request):
        body = await parse(request, CalibrateZoneReq)
        return await calibrate(lambda s: s.calibrate_zone(body.zone, body.seconds))

    @router.post("/api/control/scan_start", dependencies=[Depends(require_token)])
    async def scan_start(request: Request):
        body = await parse(request, ScanStartReq)
        if rt.sensing is not None and rt.state.armed:
            return JSONResponse({"detail": "disarm first"}, status_code=409)
        return await calibrate(lambda s: s.scan(body.label))

    @router.post("/api/control/scan_stop", dependencies=[Depends(require_token)])
    async def scan_stop():
        if rt.sensing is None:
            return JSONResponse({"detail": "sensing not available"}, status_code=503)
        rt.sensing.stop_scan()
        return {"ok": True}

    @router.post("/api/control/reset_count", dependencies=[Depends(require_token)])
    async def reset_count():
        if hasattr(rt.sensing, "reset_count"):
            rt.sensing.reset_count()
        if rt.state.mode == "sim":
            rt.state.reset_sim()
        return rt.state.snapshot()

    @router.post("/api/control/reset_demo", dependencies=[Depends(require_token)])
    async def reset_demo():
        # B2.23 demo menu (badge page): back to a clean demo without touching the audit chain. People count 0
        # and no presumed body, every open alert acknowledged (response.ack, nothing deleted), last badge and
        # the ML9 advisor's memory cleared, and one marker event in the timeline. Arm state and calibration stay.
        if hasattr(rt.sensing, "reset_count"):
            rt.sensing.reset_count()
        if rt.state.mode == "sim":
            rt.state.reset_sim()
        events = rt.bus.since(0, 10**6)
        acked = {i for e in events if e["type"] == "response.ack" for i in (e.get("related") or [])}
        open_ids = [e["id"] for e in events if e["type"].startswith("alert.") and e["id"] not in acked]
        if open_ids:
            rt.emit({"type": "response.ack", "source": "demo",
                     "title": f"Acknowledged by demo reset ({len(open_ids)} alert{'s' if len(open_ids) != 1 else ''})",
                     "related": open_ids})
        rt.state.last_badge = None
        reset = getattr(rt.intruder, "reset", None)
        if callable(reset):
            reset()
        rt.emit({"type": "response.demo_reset", "source": "demo", "title": "Demo reset",
                 "data": {"acknowledged": len(open_ids)}})
        return {"ok": True, "acknowledged": len(open_ids), "occupancy": rt.state.occupancy}

    @router.post("/api/control/channel", dependencies=[Depends(require_token)])
    async def control_channel(request: Request):
        body = await parse(request, ChannelReq)
        try:
            ok = rt.ingest.broadcast_command(f"CH {body.channel}")
        except (AttributeError, NotImplementedError):  # A's pipeline has no broadcast_command yet
            ok = False
        if not ok:
            return JSONResponse({"detail": "channel control not available"}, status_code=503)
        return {"ok": True}

    @router.post("/api/control/record", dependencies=[Depends(require_token)])
    async def control_record(request: Request):
        body = await parse(request, RecordReq)
        if body.action == "start" and body.scenario is None:
            raise HTTPException(422, "scenario required to start a recording")
        try:
            file = rt.ingest.record(body.action, body.scenario)
        except (AttributeError, NotImplementedError):
            return JSONResponse({"detail": "recorder not available"}, status_code=503)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return {"ok": True, "file": file}

    @router.get("/api/audit/verify")  # no token: read-only integrity status
    def audit_verify():
        rec = rt.recorder
        if rec is None:
            return JSONResponse({"detail": "recorder not available"}, status_code=503)
        rec.flush()
        path = rec.path_for(rec.clock())
        if not path.exists():
            return {"ok": True, "checked": 0, "first_bad_line": None, "file": path.name}
        return {**verify_file(path), "file": path.name}

    @router.get("/api/config/room")
    def config_room():
        if not (rt.root / "config" / "room.yaml").exists():
            return JSONResponse({"detail": "room.yaml missing"}, status_code=404)
        return load_yaml("room", rt.root)

    @router.get("/api/csf")
    def csf_dict():
        return csf.as_dict() if csf is not None else CSF_FALLBACK

    @router.get("/api/csf/coverage")
    def csf_coverage():
        return as_coverage_dict()

    @router.post("/api/radio/aps", dependencies=[Depends(require_token)])
    async def radio_aps(request: Request):
        rt.state.radio["aps"] = (await parse(request, ApsReq)).aps  # snapshot()["radio"] serves it
        return {"ok": True}

    mode_lock = asyncio.Lock()  # one switch at a time: never two sources feeding the bus

    @router.post("/api/control/mode", dependencies=[Depends(require_token)])
    async def control_mode(request: Request):
        body = await parse(request, ModeReq)
        file = None
        if body.mode == "replay":
            if not body.file:
                raise HTTPException(422, "file required for replay")
            recordings = (rt.root / "recordings").resolve()
            path = (rt.root / body.file).resolve()  # absolute input replaces rt.root; .. and symlinks are resolved
            if not path.is_relative_to(recordings) or not path.is_file():
                raise HTTPException(422, "file must be an existing recording inside recordings/")
            file = str(path)
        async with mode_lock:
            await rt.ingest.set_mode(body.mode, file)
            rt.state.set_mode(body.mode)
            if body.mode == "sim":
                rt.state.reset_sim()
            rt.bus.publish(make_event("system.mode", source="operator", title=f"Mode: {body.mode.upper()}",
                                      data={"mode": body.mode}, clock=rt.clock))
        return {"mode": body.mode}

    scenario_task: list[asyncio.Task] = []  # at most one running; the list also keeps a strong ref

    @router.get("/api/sim/scenarios")
    def sim_scenarios():
        return {"scenarios": [{"name": n, "description": s["description"], "duration_s": scenario_duration(n)}
                              for n, s in SCENARIOS.items()]}

    @router.post("/api/sim/scenario", dependencies=[Depends(require_token)])
    async def sim_scenario(request: Request):
        name = (await parse(request, ScenarioReq)).name
        if name not in SCENARIOS:
            raise HTTPException(404, "unknown scenario")
        if rt.state.mode != "sim":
            raise HTTPException(409, "switch to sim mode first")
        if scenario_task and not scenario_task[0].done():
            raise HTTPException(409, "scenario already running")
        scenario_task[:] = [asyncio.create_task(run_scenario(rt, name))]
        return {"started": name, "duration_s": scenario_duration(name)}

    if rt.sensing is None:
        log.warning("no sensing engine: /ws/sensing disabled")
    else:
        try:
            from bvl.sensing.debug_ws import make_sensing_ws
            router.add_api_websocket_route("/ws/sensing", make_sensing_ws(rt.sensing))
        except ImportError:
            log.warning("bvl.sensing.debug_ws missing: /ws/sensing disabled")

    @router.get("/api/badge/cards")  # no token: holder names and ids only, never a raw UID
    def badge_cards():
        return {"cards": badge_emu.public_cards()}

    @router.post("/api/badge/tap", dependencies=[Depends(require_token)])
    async def badge_tap(request: Request):
        card = (await parse(request, BadgeTapReq)).card
        if rt.state.mode == "replay":
            raise HTTPException(409, "replay mode: a tap would mix live swipes into the recording")
        try:
            ev = badge_emu.tap(card, rt.emit)
        except KeyError:
            raise HTTPException(404, "unknown card")
        except (ValueError, RuntimeError) as e:  # bad UID in badges.yaml, BVL_SALT missing
            raise HTTPException(422, str(e))
        if ev is None:
            raise HTTPException(422, "swipe dropped")
        return {"id": ev["id"], "holder": ev["data"]["holder"], "authorized": ev["data"]["authorized"]}

    @router.get("/api/report/{alert_id}")  # no token: the dashboard link opens in a new tab, read-only
    def report(alert_id: str, format: str = "html"):
        r = build_report(rt, alert_id)
        if r is None:
            return JSONResponse({"detail": "alert not found"}, status_code=404)
        if format == "md":
            return PlainTextResponse(render_md(r), media_type="text/markdown")
        if format == "csv":   # A1.16: the path of this incident
            text = render_csv(r)
            if text is None:
                return JSONResponse({"detail": "no path recorded"}, status_code=404)
            return PlainTextResponse(text, media_type="text/csv",
                                     headers={"Content-Disposition": f'attachment; filename="path-{alert_id}.csv"'})
        return HTMLResponse(render_html(r))

    @router.get("/api/track/export", dependencies=[Depends(require_token)])
    def track_export(minutes: int = 10, format: str = "html"):
        # A1.16: where the motion was in the last N minutes (no alert needed): standalone HTML file or CSV
        minutes = max(1, min(int(minutes), 120))
        now = rt.clock()
        t = track_report.build_track(rt, now - minutes * 60, now)
        if t is None:
            return JSONResponse({"detail": "no sensing: no path"}, status_code=404)
        stamp = time.strftime("%Y%m%d-%H%M", time.localtime(now))
        if format == "csv":
            return PlainTextResponse(track_report.render_csv(t), media_type="text/csv",
                                     headers={"Content-Disposition": f'attachment; filename="path-{stamp}.csv"'})
        title = f"Path, last {minutes} min (until {time.strftime('%H:%M:%S', time.localtime(now))})"
        page = track_report.render_page(t, title, REPORT_CSS, REPORT_FOOTER)
        return HTMLResponse(page, headers={"Content-Disposition": f'attachment; filename="path-{stamp}.html"'})

    def with_token(name: str) -> str:
        html = (rt.root / "dashboard" / name).read_text(encoding="utf-8")
        return html.replace(MARKER, f'<script>window.BVL_TOKEN="{rt.token}";</script>')

    @router.get("/", response_class=HTMLResponse)
    @router.get("/index.html", response_class=HTMLResponse)
    def index():
        return with_token("index.html")

    @router.get("/badge.html", response_class=HTMLResponse)  # D1.6 tap page: token injected like index.html
    def badge_page():
        if not (rt.root / "dashboard" / "badge.html").is_file():
            return JSONResponse({"detail": "badge.html missing"}, status_code=404)
        return with_token("badge.html")

    return router
