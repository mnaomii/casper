"""Desk-agent hub: /ws/agent handshake, command channel, cmd_result -> response.* events (contract §12.2, §17)."""
import logging
import secrets
import threading

from fastapi import WebSocket, WebSocketDisconnect

from bvl.core.events import complete_incoming, make_event
from bvl.core.security import report_auth_failure, token_ok

log = logging.getLogger("bvl")

RELEASE_LIKE = ("release", "resume", "usb_unblock")


class AgentHub:
    def __init__(self, rt, cmd_timeout_s: float = 5.0):
        self.rt = rt
        self.cmd_timeout_s = cmd_timeout_s
        self._conns: dict[str, WebSocket] = {}
        self._caps: dict[str, list] = {}
        self._pending: dict[str, dict] = {}
        self._lock = threading.Lock()

    def connected_hosts(self) -> list[str]:
        return list(self._conns)

    def _publish(self, type_: str, host: str, title: str, severity: str, data: dict) -> None:
        self.rt.bus.publish(make_event(type_, severity=severity, source="engine", title=title, host=host,
                                       data=data, clock=self.rt.clock))

    async def handle_ws(self, ws: WebSocket) -> None:
        await ws.accept()
        host = None
        try:
            hello = await ws.receive_json()
            if not isinstance(hello, dict):
                hello = {}
            h = hello.get("host")
            if hello.get("kind") != "hello" or not isinstance(h, str) or not h or not token_ok(hello.get("token"), self.rt.token):
                report_auth_failure(self.rt, "ws/agent", ws.client.host if ws.client else "?")
                await ws.close(code=4401)
                return
            host = h
            old = self._conns.get(host)
            self._conns[host] = ws
            self._caps[host] = list(hello.get("capabilities") or [])
            if old is not None:
                try:
                    await old.close(code=1000)
                except Exception:
                    pass
            await ws.send_json({"kind": "welcome"})
            self.rt.state.set_agent(host, connected=True)
            self._publish("system.agent", host, f"Agent connected: {host}", "info", {"host": host, "connected": True})
            while True:
                msg = await ws.receive_json()
                if isinstance(msg, dict):
                    await self._on_message(ws, host, msg)
        except (WebSocketDisconnect, ValueError, KeyError, RuntimeError):  # bad JSON or closed socket ends the session
            pass
        finally:
            if host is not None and self._conns.get(host) is ws:
                del self._conns[host]
                self._caps.pop(host, None)
                self.rt.state.set_agent(host, connected=False)
                self._publish("system.agent", host, f"Agent disconnected: {host}", "info",
                              {"host": host, "connected": False})

    async def _on_message(self, ws: WebSocket, host: str, msg: dict) -> None:
        kind = msg.get("kind")
        if kind == "ping":
            await ws.send_json({"kind": "pong"})
        elif kind == "event":
            try:
                raw = msg.get("event")
                if not isinstance(raw, dict):
                    raise ValueError("event must be an object")
                ev = complete_incoming(raw, self.rt.clock)
                ev["source"], ev["host"] = f"agent:{host}", host
                self.rt.bus.publish(ev)
                if ev["type"] == "response.release" and ev["data"].get("by") == "failsafe":
                    self.rt.state.set_agent(host, isolated=False, suspended_pids=[])
            except ValueError as e:
                log.warning("dropped invalid event from agent %s: %s", host, e)
        elif kind == "cmd_result":
            self._on_result(host, msg)

    def send_command(self, host: str, cmd: str, args: dict | None = None, reason: str = "") -> str:
        cmd_id = "c_" + secrets.token_hex(2)
        args = args or {}
        ws = self._conns.get(host)
        loop = self.rt.loop
        if ws is None or loop is None:
            self._publish("response.failed", host, f"{cmd.capitalize()} failed on {host}", "medium",
                          {"cmd": cmd, "host": host, "error": "agent not connected", "cmd_id": cmd_id})
            return cmd_id
        with self._lock:
            self._pending[cmd_id] = {"host": host, "cmd": cmd, "args": args}

        def start() -> None:
            loop.create_task(self._send(ws, host, cmd_id, cmd, args))
            loop.call_later(self.cmd_timeout_s, self._timeout, cmd_id)

        loop.call_soon_threadsafe(start)
        log.info("cmd %s %s -> %s (%s)", cmd_id, cmd, host, reason)
        return cmd_id

    async def _send(self, ws: WebSocket, host: str, cmd_id: str, cmd: str, args: dict) -> None:
        try:
            await ws.send_json({"kind": "cmd", "cmd_id": cmd_id, "cmd": cmd, "args": args})
        except Exception as e:  # the timeout reports it
            log.warning("could not send %s to %s: %s", cmd_id, host, type(e).__name__)

    def _timeout(self, cmd_id: str) -> None:
        with self._lock:
            p = self._pending.pop(cmd_id, None)
        if p is not None:
            self._publish("response.failed", p["host"], f"{p['cmd'].capitalize()} failed on {p['host']}", "medium",
                          {"cmd": p["cmd"], "host": p["host"], "error": f"no cmd_result within {self.cmd_timeout_s:g} s",
                           "cmd_id": cmd_id})

    def _on_result(self, host: str, msg: dict) -> None:
        with self._lock:
            p = self._pending.get(msg.get("cmd_id"))
            if p is None or p["host"] != host:
                return
            del self._pending[msg["cmd_id"]]
        cmd, args, ok = p["cmd"], p["args"], bool(msg.get("ok"))
        data = {"host": host, "ok": ok, "detail": msg.get("detail"), "cmd_id": msg["cmd_id"]}
        release = cmd in RELEASE_LIKE
        if release:
            data["by"] = args.get("by", "rule")
        data["csf"] = ["RC.RP"] if release else ["RS.MI-01"]
        st = self.rt.state.agents.get(host) or {}
        upd: dict = {}
        if cmd == "suspend":
            type_, title = "response.suspend", f"Suspended {args.get('process')} on {host}"
            data.update(pid=args.get("pid"), process=args.get("process"))
            if ok:
                upd = {"suspended_pids": [*st.get("suspended_pids", []), args.get("pid")]}
        elif cmd == "resume":
            type_, title = "response.release", f"Resumed {args.get('process') or 'process'} on {host}"
            data["cmd"] = "resume"
            if ok:
                upd = {"suspended_pids": [x for x in st.get("suspended_pids", []) if x != args.get("pid")]}
        elif cmd == "release":
            type_, title = "response.release", f"Released {host}"
            upd = {"locked": False, "isolated": False} if ok else {}
        elif cmd == "isolate":
            type_, title = "response.isolate", f"Isolated {host}"
            upd = {"isolated": True} if ok else {}
        elif cmd == "lock":
            type_, title = "response.lock", f"Locked {host}"
            upd = {"locked": True} if ok else {}
        else:
            type_ = "response.release" if release else "response.lock"
            title = f"{cmd} on {host}"
            data["cmd"] = cmd
        if not ok:
            title = f"{cmd.capitalize()} failed on {host}"
        if upd:
            self.rt.state.set_agent(host, **upd)
        self._publish(type_, host, title, "info" if ok else "medium", data)
