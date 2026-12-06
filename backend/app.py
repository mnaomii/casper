"""FastAPI entry: `uvicorn app:app --app-dir backend`."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from bvl.core.agents import AgentHub
from bvl.core.api import build_router
from bvl.core.bus import EventBus
from bvl.core.config import load_env, load_yaml, repo_root
from bvl.core.engine import RuleEngine
from bvl.core.ingest_glue import IngestGlue
from bvl.core.instance_lock import InstanceLock
from bvl.core.intruder_live import attach_intruder
from bvl.core.recorder import Recorder
from bvl.core.runtime import Runtime
from bvl.core.enrich import make_body_check_enricher
from bvl.core.state import RoomState

log = logging.getLogger("bvl")


async def _every(period: float, fn) -> None:
    while True:
        try:
            await fn()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("background task %s failed", getattr(fn, "__name__", fn))
        await asyncio.sleep(period)


def _tasks(rt: Runtime) -> list:
    async def engine_tick():
        if rt.engine is not None:
            rt.engine.tick(rt.clock())

    async def sensing_tick():
        if rt.sensing is not None:
            rt.sensing.tick(rt.clock())

    async def state_broadcast():
        if rt.sensing is not None:
            frag = rt.sensing.state_fragment()
            if rt.track is not None:   # A1.16: smoothed dot for the map + recorded path for the report
                frag["track"] = rt.track.tick(rt.clock(), frag)
            rt.state.set_sensing_fragment(frag)
        rt.bus.publish_ui({"kind": "state", "state": rt.state.snapshot()})

    async def recorder_flush():
        if rt.recorder is not None:
            rt.recorder.flush()
        if rt.track is not None:
            rt.track.flush()

    async def intruder_tick():
        rt.intruder.tick(rt.clock())

    tasks = [(0.2, engine_tick), (0.1, sensing_tick), (0.2, state_broadcast), (1.0, recorder_flush)]
    if rt.intruder is not None:  # ML9, advisory; absent when ml_intruder.mode is off
        tasks.append((0.2, intruder_tick))
    return tasks


def create_app(root: Path | None = None, start_background: bool = True) -> FastAPI:
    env = load_env(root)
    if not env["BVL_TOKEN"]:
        raise RuntimeError("BVL_TOKEN not set: copy .env.example to .env and fill it")
    start_mode = os.environ.get("BVL_START_MODE") or "live"  # B1.7c; CI scenarios (B6.5) boot in sim
    if start_mode not in ("live", "sim"):
        raise RuntimeError(f"BVL_START_MODE must be live or sim, got {start_mode!r}")
    room_cfg, hosts_cfg, rules_cfg = (load_yaml(n, root) for n in ("room", "hosts", "rules"))
    bus = EventBus()
    state = RoomState(room_cfg, hosts_cfg)
    state.set_mode(start_mode)
    bus.add_enricher(make_body_check_enricher(state))
    bus.add_listener(state.apply_event)
    rt = Runtime(root=root or repo_root(), token=env["BVL_TOKEN"], salt=env["BVL_SALT"] or "", room_cfg=room_cfg,
                 hosts_cfg=hosts_cfg, rules_cfg=rules_cfg, bus=bus, state=state)
    rt.recorder = Recorder(rt.root / "data", clock=rt.clock, chain=True)
    bus.attach_recorder(rt.recorder)
    rt.hub = AgentHub(rt)
    try:
        from bvl.sensing.engine import SensingEngine
        rt.sensing = SensingEngine(room_cfg, rt.emit, enable_ml=True)   # ML5: room.yaml sensing.ml
    except ImportError:
        log.warning("bvl.sensing.engine missing: running without sensing")
    if rt.sensing is not None:
        from bvl.sensing.track import TrackFeed
        rt.track = TrackFeed(room_cfg, rt.root / "data")   # A1.16
    rt.ingest = IngestGlue(rt)  # after sensing: A's pipeline routes records to it
    try:
        from bvl.rules import RULES
    except ImportError:
        log.warning("bvl.rules missing: running without rules")
        RULES = []
    rt.engine = RuleEngine(rt, RULES)
    bus.attach_engine_queue(rt.engine.queue)
    rt.intruder = attach_intruder(rt)  # ML9: None unless config/room.yaml ml_intruder.mode is shadow

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        lock = InstanceLock(rt.root / "data").acquire() if start_background else None  # one writer per data/
        rt.loop = bus.loop = asyncio.get_running_loop()
        tasks = ([asyncio.create_task(_every(p, f)) for p, f in _tasks(rt)] + [asyncio.create_task(rt.engine.run())]
                 if start_background else [])
        if start_background and rt.state.mode == "live":
            rt.ingest.start(rt.loop)  # serial sources on; POST /api/control/mode switches them later
        yield
        rt.ingest.stop()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if rt.track is not None:
            rt.track.recorder.close()
        rt.recorder.close()
        if lock is not None:
            lock.release()

    app = FastAPI(lifespan=lifespan)
    app.state.rt = rt
    app.include_router(build_router(rt))
    app.mount("/", StaticFiles(directory=rt.root / "dashboard", check_dir=False))  # last: must not shadow /api
    return app


app = create_app()
