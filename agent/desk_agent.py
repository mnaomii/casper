"""BVL desk agent (role C, card C1.1).

Runs on DESK-01 in an elevated PowerShell of the logged-in user (NOT as a service):

    .venv\\Scripts\\python.exe agent\\desk_agent.py [--config agent\\agent.yaml]

Connects to the backend's ``/ws/agent`` (contract §12.2), says hello, pings every 5 s,
forwards events emitted by tickers/modules and executes ``cmd`` messages by calling the
registered command handlers. Survives backend restarts (exponential backoff, max 10 s).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import queue
import sys
import threading
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:  # agent modules are flat top-level modules (`import actions`)
    sys.path.insert(0, str(_HERE))

import actions  # noqa: E402
import exfil_monitor  # noqa: E402
from allowlist import Allowlist  # noqa: E402
import isolation  # noqa: E402
import module_loader  # noqa: E402
import procctl  # noqa: E402
import session_monitor  # noqa: E402
import winlog  # noqa: E402
import websockets  # noqa: E402
import yaml  # noqa: E402
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidURI  # noqa: E402

AGENT_VERSION = "0.2.0"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
QUEUE_MAX = 200
CMD_TIMEOUT_HINT_S = 4.0

log = logging.getLogger("desk_agent")

DEFAULTS: dict = {
    "soc_ip": "192.168.43.10",
    "host": "DESK-01",
    "user": "ana",
    "token_env": "BVL_TOKEN",
    "isolation_failsafe_min": 10,
    "exfil": {"min_rate_bps": 2000000, "sustain_s": 3, "sample_s": 1.0},
    "modules": [],
    "module_cfg": {},
    "windows_security_log": False,
}


def load_config(path: str | Path) -> dict:
    """Read agent.yaml, fill missing keys with the defaults. Raises ValueError without backend_ws."""
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    if not isinstance(raw, dict):
        raise ValueError("agent config must be a mapping")
    if not raw.get("backend_ws"):
        raise ValueError("missing backend_ws")
    cfg = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
           for k, v in DEFAULTS.items()}
    for key, value in raw.items():
        if key == "exfil" and isinstance(value, dict):
            cfg["exfil"].update(value)
        elif value is None and key in ("modules", "module_cfg"):
            continue
        else:
            cfg[key] = value
    return cfg


def load_env(repo_root: Path) -> None:
    """Parse <repo_root>/.env (KEY=VALUE lines) into os.environ without overriding existing values."""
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


def backoff_delay(attempt: int) -> float:
    """attempt 0,1,2,3,4,5.. -> 1,2,4,8,10,10 seconds."""
    return float(min(10, 2 ** max(0, attempt)))


class DeskAgent:
    def __init__(self, cfg: dict, token: str, *, ping_period_s: float = 5.0, backoff=backoff_delay) -> None:
        self.cfg = cfg
        self.token = token
        self.host: str = cfg["host"]
        self.last_lock_cmd_ts: float | None = None
        self._ping_period_s = ping_period_s
        self._backoff = backoff
        self._queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._unsent: dict | None = None
        self._commands: dict = {}
        self._tickers: dict = {}
        self._last_emit: dict[str, float] = {}
        self._stopping = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_evt: asyncio.Event | None = None

    # ------------------------------------------------------------ public API
    def emit(self, event: dict) -> None:
        """Thread-safe. Queue an event (no id/ts, contract §11) for the backend."""
        ev = dict(event)
        ev.setdefault("host", self.host)
        ev.setdefault("source", f"agent:{self.host}")
        ev.setdefault("layer", "digital")
        ev.setdefault("severity", "info")
        if isinstance(ev.get("title"), str) and len(ev["title"]) > 80:
            ev["title"] = ev["title"][:80]
        self._last_emit[str(ev.get("type"))] = time.time()
        try:
            self._queue.put_nowait(ev)
        except queue.Full:
            log.warning("event queue full (%d), dropping %s", QUEUE_MAX, ev.get("type"))

    def register_command(self, name: str, fn) -> None:
        if name in self._commands:
            raise ValueError(f"command {name} already registered")
        self._commands[name] = fn

    def add_ticker(self, name: str, fn, period_s: float) -> None:
        if name in self._tickers:
            raise ValueError(f"ticker {name} already registered")
        self._tickers[name] = (fn, float(period_s))

    def capabilities(self) -> list[str]:
        return list(self._commands)

    def last_emit_ts(self, type: str) -> float | None:  # noqa: A002 (name fixed by the card)
        return self._last_emit.get(type)

    def stop(self) -> None:
        self._stopping.set()
        loop, evt = self._loop, self._stop_evt
        if loop is not None and evt is not None:
            try:
                loop.call_soon_threadsafe(evt.set)
            except RuntimeError:
                pass  # loop already closed

    # ------------------------------------------------------------- main loop
    async def run(self) -> None:
        """Forever: connect -> hello -> serve; on any error/close wait backoff(attempt) and retry."""
        self._loop = asyncio.get_running_loop()
        self._stop_evt = asyncio.Event()
        if self._stopping.is_set():
            return
        # Tickers run independently of the connection: the session monitor and the
        # isolation failsafe must keep working while the backend is unreachable.
        tickers = [asyncio.create_task(self._ticker_loop(n, fn, p), name=f"ticker:{n}")
                   for n, (fn, p) in self._tickers.items()]
        attempt = 0
        try:
            while not self._stopping.is_set():
                connected = await self._race_stop(self._connect_and_serve())
                if self._stopping.is_set():
                    break
                if connected:
                    attempt = 0
                delay = self._backoff(attempt)
                attempt += 1
                await self._race_stop(asyncio.sleep(delay))
        finally:
            for t in tickers:
                t.cancel()
            await asyncio.gather(*tickers, return_exceptions=True)

    async def _race_stop(self, coro):
        """Run coro until it finishes or stop() is called. Returns coro's result (or None)."""
        task = asyncio.ensure_future(coro)
        stopper = asyncio.ensure_future(self._stop_evt.wait())
        try:
            done, _ = await asyncio.wait({task, stopper}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (task, stopper):
                if not t.done():
                    t.cancel()
            await asyncio.gather(task, stopper, return_exceptions=True)
        if task in done and not task.cancelled():
            return task.result()
        return None

    async def _connect_and_serve(self) -> bool:
        """One connection lifetime. Returns True if a welcome was received."""
        url = self.cfg["backend_ws"]
        welcomed = False
        try:
            async with websockets.connect(url, open_timeout=5, ping_interval=None, max_size=2**20) as ws:
                hello = {
                    "kind": "hello",
                    "host": self.host,
                    "token": self.token,
                    "agent_version": AGENT_VERSION,
                    "capabilities": self.capabilities(),
                }
                await ws.send(json.dumps(hello))
                reply = json.loads(await asyncio.wait_for(ws.recv(), 5))
                if not isinstance(reply, dict) or reply.get("kind") != "welcome":
                    log.warning("unexpected reply to hello: %r", reply)
                    return False
                welcomed = True
                log.info("connected to %s as %s", url, self.host)
                await self._serve(ws)
        except asyncio.CancelledError:
            raise
        except ConnectionClosed as exc:
            code = exc.rcvd.code if exc.rcvd is not None else None
            if code == 4401:
                log.error("backend rejected the token (4401)")
            else:
                log.warning("connection to %s closed (code %s)", url, code)
        except (OSError, TimeoutError, asyncio.TimeoutError, InvalidHandshake, InvalidURI) as exc:
            log.warning("cannot connect to %s: %s: %s", url, type(exc).__name__, exc)
        except ValueError as exc:  # bad JSON from the server
            log.warning("protocol error from %s: %s", url, exc)
        return welcomed

    async def _serve(self, ws) -> None:
        tasks = [
            asyncio.create_task(self._recv_loop(ws), name="recv"),
            asyncio.create_task(self._ping_loop(ws), name="ping"),
            asyncio.create_task(self._sender_loop(ws), name="sender"),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in tasks:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        for t in done:
            exc = t.exception()
            if exc is not None:
                raise exc

    async def _recv_loop(self, ws) -> None:
        pending: set = set()
        try:
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    log.warning("ignoring non-JSON message from backend")
                    continue
                if isinstance(msg, dict) and msg.get("kind") == "cmd":
                    t = asyncio.create_task(self._handle_cmd(ws, msg))
                    pending.add(t)
                    t.add_done_callback(pending.discard)
                # pong and anything else: ignore
        finally:
            for t in pending:
                t.cancel()

    async def _handle_cmd(self, ws, msg: dict) -> None:
        cmd_id = msg.get("cmd_id")
        cmd = msg.get("cmd")
        args = msg.get("args") or {}
        handler = self._commands.get(cmd)
        if handler is None:
            ok, detail = False, f"unknown command: {cmd}"
        else:
            started = time.monotonic()
            try:
                result = await asyncio.to_thread(handler, args)
                ok, detail = bool(result[0]), str(result[1])
            except Exception as exc:  # noqa: BLE001 (handler errors are reported, never fatal)
                ok, detail = False, f"error: {type(exc).__name__}: {exc}"
            took = time.monotonic() - started
            if took > CMD_TIMEOUT_HINT_S:
                log.warning("cmd %s took %.1f s (backend times out after 5 s)", cmd, took)
        log.info("cmd %s -> ok=%s detail=%s", cmd, ok, detail)
        try:
            await ws.send(json.dumps({"kind": "cmd_result", "cmd_id": cmd_id, "ok": ok, "detail": detail}))
        except ConnectionClosed:
            log.warning("could not send cmd_result for %s: connection closed", cmd_id)

    async def _ping_loop(self, ws) -> None:
        while True:
            await asyncio.sleep(self._ping_period_s)
            await ws.send(json.dumps({"kind": "ping"}))

    async def _sender_loop(self, ws) -> None:
        while True:
            if self._unsent is None:
                try:
                    self._unsent = self._queue.get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.05)
                    continue
            await ws.send(json.dumps({"kind": "event", "event": self._unsent}, default=str))
            self._unsent = None

    async def _ticker_loop(self, name: str, fn, period_s: float) -> None:
        while True:
            await asyncio.sleep(period_s)
            try:
                await asyncio.to_thread(fn)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 (a ticker must never stop the loop)
                log.exception("ticker %s failed", name)


def _pid(args) -> int | None:
    pid = args.get("pid") if isinstance(args, dict) else None
    return pid if isinstance(pid, int) and not isinstance(pid, bool) else None


def _pid_cmd(fn):
    """Wrap a pid action as a command handler taking {"pid": <int>}."""
    def handler(args: dict) -> tuple[bool, str]:
        pid = _pid(args)
        return (False, "missing or invalid pid") if pid is None else fn(pid)
    return handler


def build_agent(cfg: dict, token: str) -> DeskAgent:
    """Create the agent and register built-in commands/tickers (later cards add one line each)."""
    agent = DeskAgent(cfg, token)

    def cmd_lock(args: dict) -> tuple[bool, str]:
        ok, detail = actions.lock_workstation()
        if ok:
            agent.last_lock_cmd_ts = time.time()
        return ok, detail

    agent.register_command("lock", cmd_lock)
    agent.register_command("suspend", _pid_cmd(lambda pid: procctl.suspend_pid(pid, os.getpid())))
    agent.register_command("resume", _pid_cmd(procctl.resume_pid))
    # one warm powershell.exe for isolate/release/failsafe: a fresh one per script missed the 5 s deadline
    runner = isolation.PsWorker() if sys.platform == "win32" else isolation.run_ps
    iso = agent.isolation = isolation.Isolation(cfg["soc_ip"], host=cfg["host"], runner=runner)
    agent.register_command("isolate", iso.isolate)
    agent.register_command("release", iso.release)
    agent.add_ticker("failsafe", lambda: iso.failsafe_tick(cfg["isolation_failsafe_min"], agent.emit), 1.0)
    mon = exfil_monitor.ExfilMonitor(cfg["host"], cfg["exfil"], Allowlist.from_file(), agent.emit)
    agent.add_ticker("exfil", mon.sample, cfg["exfil"]["sample_s"])
    if cfg.get("windows_security_log"):
        wlm = winlog.WinSecurityLogMonitor(cfg["host"], cfg["user"], agent.emit)
        agent.add_ticker("winlog", wlm.tick, 2.0)
    sm = session_monitor.SessionMonitor(cfg["host"], cfg["user"], agent.emit, lambda: agent.last_lock_cmd_ts)
    agent.add_ticker("session", sm.tick, 0.5)
    module_loader.register_modules(
        agent, module_loader.load_modules(cfg["modules"], cfg["host"], cfg.get("module_cfg", {}), agent.emit))
    return agent


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    parser = argparse.ArgumentParser(description="BVL desk agent")
    parser.add_argument("--config", default=str(_HERE / "agent.yaml"))
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    load_env(_HERE.parent)
    token_env = cfg.get("token_env") or "BVL_TOKEN"
    token = os.environ.get(token_env)
    if not token:
        print(f"{token_env} missing (set it in .env)", file=sys.stderr)
        return 2
    agent = build_agent(cfg, token)
    log.info("desk agent %s for %s -> %s, commands %s",
             AGENT_VERSION, agent.host, cfg["backend_ws"], agent.capabilities())
    if isinstance(agent.isolation.runner, isolation.PsWorker):
        threading.Thread(target=agent.isolation.runner.warm_up, name="ps-warm-up", daemon=True).start()
    try:
        asyncio.run(agent.run())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
