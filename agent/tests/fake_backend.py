"""Fake stand-in for B's backend (card C1.9).

Speaks the parts of the contract the agent, the portal and the attack scripts need
(contract §12.1 / §12.2): ``WS /ws/agent``, ``POST /api/events``, ``POST /api/auth/check``,
plus a few ``/fake/*`` dev routes. Used by pytest (in a thread) and by humans (standalone):

    py agent\\tests\\fake_backend.py --port 8000 --token test-token --decision deny

While running standalone, type ``a`` (allow), ``d`` (deny) or ``s`` (stats) + Enter.
"""

from __future__ import annotations

import argparse
import asyncio
import hmac
import secrets
import socket
import sys
import threading
import time

import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

REASONS = {
    "allow": "Login verified by physical presence",
    "deny": "No one is physically at DESK-01",
}


def _free_port(host: str) -> int:
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind((host if host != "0.0.0.0" else "127.0.0.1", 0))
        return probe.getsockname()[1]
    finally:
        probe.close()


class FakeBackend:
    def __init__(
        self,
        token: str = "test-token",
        port: int = 0,
        decision: str = "allow",
        host: str = "127.0.0.1",
    ) -> None:
        if decision not in REASONS:
            raise ValueError("decision must be 'allow' or 'deny'")
        self.token = token
        self.port = port
        self.host = host
        self.decision = decision
        self.received: list[dict] = []
        self.events: list[dict] = []
        self.auth_checks: list[dict] = []
        self.rest_log: list[dict] = []
        self._lock = threading.Lock()
        self._sockets: dict[str, tuple[WebSocket, asyncio.AbstractEventLoop]] = {}
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.app = self._build_app()

    # ------------------------------------------------------------------ app
    def _auth_ok(self, request: Request) -> bool:
        header = request.headers.get("authorization", "")
        expected = f"Bearer {self.token}"
        return hmac.compare_digest(header.encode("utf-8"), expected.encode("utf-8"))

    def _record(self, lst: list, item) -> None:
        with self._lock:
            lst.append(item)

    def _build_app(self) -> FastAPI:
        app = FastAPI(title="BVL fake backend")

        async def _json_body(request: Request):
            try:
                return await request.json()
            except Exception:
                return None

        @app.websocket("/ws/agent")
        async def ws_agent(ws: WebSocket) -> None:
            await ws.accept()
            loop = asyncio.get_running_loop()
            host = None
            try:
                hello = await ws.receive_json()
                self._record(self.received, hello)
                if (
                    not isinstance(hello, dict)
                    or hello.get("kind") != "hello"
                    or not isinstance(hello.get("token"), str)
                    or not hmac.compare_digest(hello["token"].encode("utf-8"), self.token.encode("utf-8"))
                ):
                    await ws.close(code=4401)
                    return
                host = str(hello.get("host"))
                with self._lock:
                    self._sockets[host] = (ws, loop)
                await ws.send_json({"kind": "welcome"})
                while True:
                    msg = await ws.receive_json()
                    self._record(self.received, msg)
                    if not isinstance(msg, dict):
                        continue
                    kind = msg.get("kind")
                    if kind == "ping":
                        await ws.send_json({"kind": "pong"})
                    elif kind == "event" and isinstance(msg.get("event"), dict):
                        self._record(self.events, msg["event"])
            except (WebSocketDisconnect, RuntimeError):
                pass
            finally:
                if host is not None:
                    with self._lock:
                        cur = self._sockets.get(host)
                        if cur is not None and cur[0] is ws:
                            del self._sockets[host]

        @app.post("/api/events")
        async def api_events(request: Request):
            body = await _json_body(request)
            ok = self._auth_ok(request)
            self._record(self.rest_log, {"path": "/api/events", "auth_ok": ok, "body": body})
            if not ok:
                return JSONResponse({"detail": "unauthorized"}, status_code=401)
            self._record(self.events, body)
            return {"id": "e_fake" + secrets.token_hex(3)}

        @app.post("/api/auth/check")
        async def api_auth_check(request: Request):
            body = await _json_body(request)
            ok = self._auth_ok(request)
            self._record(self.rest_log, {"path": "/api/auth/check", "auth_ok": ok, "body": body})
            if not ok:
                return JSONResponse({"detail": "unauthorized"}, status_code=401)
            self._record(self.auth_checks, body)
            decision = self.decision
            return {"decision": decision, "reason": REASONS[decision]}

        @app.post("/fake/decision")
        async def fake_decision(request: Request):
            body = await _json_body(request) or {}
            decision = body.get("decision") if isinstance(body, dict) else None
            if decision not in REASONS:
                return JSONResponse({"detail": "decision must be allow or deny"}, status_code=400)
            self.decision = decision
            return {"decision": self.decision}

        @app.post("/fake/cmd")
        async def fake_cmd(request: Request):
            body = await _json_body(request) or {}
            if not isinstance(body, dict) or not body.get("host") or not body.get("cmd"):
                return JSONResponse({"detail": "host and cmd required"}, status_code=400)
            host, cmd, args = body["host"], body["cmd"], body.get("args")
            if host not in self.connected_hosts():
                return JSONResponse({"detail": f"host {host} not connected"}, status_code=404)
            ws, _loop = self._sockets[host]
            cmd_id = "c_" + secrets.token_hex(2)
            await ws.send_json({"kind": "cmd", "cmd_id": cmd_id, "cmd": cmd, "args": args or {}})
            return {"cmd_id": cmd_id}

        @app.get("/fake/log")
        async def fake_log():
            with self._lock:
                return {
                    "received": list(self.received),
                    "events": list(self.events),
                    "auth_checks": list(self.auth_checks),
                }

        return app

    # ------------------------------------------------------------- control
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        if self.port == 0:
            self.port = _free_port(self.host)
        config = uvicorn.Config(
            self.app,
            host=self.host,
            port=self.port,
            log_level="warning",
            lifespan="off",
            timeout_graceful_shutdown=2,
        )
        server = uvicorn.Server(config)
        self._server = server
        self._thread = threading.Thread(target=server.run, name="fake-backend", daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if server.started:
                return
            if not self._thread.is_alive():
                break
            time.sleep(0.02)
        raise RuntimeError(f"fake backend did not start on {self.host}:{self.port}")

    def stop(self) -> None:
        server, thread = self._server, self._thread
        if server is None or thread is None:
            return
        server.should_exit = True
        thread.join(timeout=5.0)
        with self._lock:
            self._sockets.clear()
        self._server = None
        self._thread = None

    def connected_hosts(self) -> list[str]:
        with self._lock:
            return list(self._sockets)

    def send_cmd(self, host: str, cmd: str, args: dict | None = None) -> str:
        with self._lock:
            entry = self._sockets.get(host)
        if entry is None:
            raise RuntimeError(f"host {host} is not connected")
        ws, loop = entry
        cmd_id = "c_" + secrets.token_hex(2)
        msg = {"kind": "cmd", "cmd_id": cmd_id, "cmd": cmd, "args": args or {}}
        asyncio.run_coroutine_threadsafe(ws.send_json(msg), loop).result(timeout=2)
        return cmd_id

    def wait_for(self, predicate, timeout: float = 5.0) -> dict | None:
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                snapshot = list(self.received)
            for msg in snapshot:
                try:
                    if predicate(msg):
                        return msg
                except Exception:
                    continue
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.05)


# --------------------------------------------------------------- standalone
def _stdin_loop(fb: FakeBackend) -> None:
    for line in sys.stdin:
        key = line.strip().lower()
        if key == "a":
            fb.decision = "allow"
            print("decision is now ALLOW", flush=True)
        elif key == "d":
            fb.decision = "deny"
            print("decision is now DENY", flush=True)
        elif key == "s":
            print(
                f"received={len(fb.received)} events={len(fb.events)} "
                f"auth_checks={len(fb.auth_checks)} hosts={fb.connected_hosts()} "
                f"decision={fb.decision.upper()}",
                flush=True,
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fake BVL backend for agent/portal tests")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--token", default="test-token")
    parser.add_argument("--decision", choices=sorted(REASONS), default="allow")
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args(argv)
    fb = FakeBackend(token=args.token, port=args.port, decision=args.decision, host=args.host)
    fb.start()
    print(
        f"fake backend on {args.host}:{fb.port}, decision is now {fb.decision.upper()} "
        "(type a=allow, d=deny, s=stats, then Enter; Ctrl+C to stop)",
        flush=True,
    )
    threading.Thread(target=_stdin_loop, args=(fb,), daemon=True).start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        fb.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
