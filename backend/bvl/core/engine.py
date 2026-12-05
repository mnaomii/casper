"""Rule engine (contract §13): routes events to rules, ticks them, merges auth decisions (fail closed)."""
import asyncio
import copy
import logging
import threading
from dataclasses import dataclass

from bvl.core.events import make_event, validate_event

log = logging.getLogger("bvl")

AUTH_TIMEOUT_S = 0.3
ERROR_THROTTLE_S = 5.0
ENGINE_ERROR = {"decision": "deny", "reason": "policy engine error"}


@dataclass(frozen=True)
class Decision:
    decision: str  # "allow" | "deny"
    reason: str

    def __post_init__(self):
        if self.decision not in ("allow", "deny"):
            raise ValueError(f"decision must be 'allow' or 'deny', got {self.decision!r}")


class Rule:
    name: str = "base"
    subscribes: tuple[str, ...] = ()  # event types; an entry ending in "." matches by prefix

    def on_event(self, ev: dict, st, ctx: "RuleContext") -> None:
        return None

    def on_tick(self, now: float, st, ctx: "RuleContext") -> None:
        return None

    def on_auth_check(self, req: dict, st, ctx: "RuleContext") -> "Decision | None":
        return None


class RuleContext:
    """What a rule may do (§13.2). One context per engine call; the engine sets `rule` before each rule call."""

    def __init__(self, engine: "RuleEngine"):
        self._engine = engine
        self._rt = engine.rt
        self.rule: Rule | None = None
        self.emitted: list[dict] = []

    def now(self) -> float:
        return self._rt.clock()

    def emit(self, type, *, severity, title, layer=None, zone=None, host=None, data=None, related=()) -> dict:
        ev = make_event(type, severity=severity, layer=layer, source=f"rule:{self.rule.name}", title=title, zone=zone,
                        host=host, data=data, related=related, clock=self._rt.clock)
        validate_event(ev)
        self._rt.bus.publish(ev)
        self.emitted.append(ev)
        return ev

    def alert(self, type, *, severity, title, explanation, response, csf, zone=None, host=None, data=None,
              related=()) -> dict:
        if not type.startswith("alert."):
            raise ValueError(f"alert type must start with 'alert.', got {type!r}")
        related = list(related)
        layer = next((e["layer"] for e in map(self._rt.bus.get, related) if e is not None), "system")
        data = {**(data or {}), "explanation": explanation, "response": response, "csf": csf}
        return self.emit(type, severity=severity, title=title, layer=layer, zone=zone, host=host, data=data,
                         related=related)

    def command(self, host, cmd, args=None, reason="") -> str:
        if self._rt.hub is None:
            self._rt.bus.publish(make_event(
                "response.failed", severity="medium", source="engine", title=f"{cmd.capitalize()} failed on {host}",
                host=host, data={"cmd": cmd, "host": host, "error": "no agent hub"}, clock=self._rt.clock))
            return ""
        return self._rt.hub.send_command(host, cmd, args, reason)

    def recent(self, type_prefix, within_s, **match) -> list[dict]:
        return self._rt.bus.recent(type_prefix, within_s, now=self.now(), **match)

    def config(self, rule_name) -> dict:
        return copy.deepcopy(self._rt.rules_cfg.get(rule_name) or {})

    def cooldown(self, key, seconds) -> bool:
        k, now = (self.rule.name, key), self.now()
        last = self._engine._cooldowns.get(k)
        if last is not None and now - last < seconds:
            return False
        self._engine._cooldowns[k] = now
        return True


class RuleEngine:
    def __init__(self, rt, rules: list[Rule]):
        self.rt = rt
        self.rules = list(rules)
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=10000)  # app.py attaches it to the bus
        self._lock = threading.RLock()  # rules are not thread-safe: one rule call at a time, loop or auth thread
        self._cooldowns: dict[tuple, float] = {}
        self._errors: dict[tuple, float] = {}

    def reset_cooldowns(self) -> None:
        self._cooldowns.clear()

    async def run(self) -> None:
        while True:
            ev = await self.queue.get()
            try:
                self.handle(ev)
            except Exception:  # an engine bug on one event must not stop the consumer
                log.exception("engine: could not route an event")

    def handle(self, ev: dict) -> None:
        t = ev["type"]
        ctx = RuleContext(self)
        for rule in self.rules:
            subs = rule.subscribes
            if t in subs or any(s.endswith(".") and t.startswith(s) for s in subs):
                self._call(rule, ctx, "on_event", ev)

    def tick(self, now: float) -> None:
        ctx = RuleContext(self)
        for rule in self.rules:
            self._call(rule, ctx, "on_tick", now)

    async def auth_check(self, req: dict) -> dict:
        ctx = RuleContext(self)
        try:
            res = await asyncio.wait_for(asyncio.to_thread(self._auth_sync, req, ctx), timeout=AUTH_TIMEOUT_S)
        except Exception:  # engine failure or timeout: fail closed (§13.3)
            log.warning("auth check failed closed", exc_info=True)
            res = dict(ENGINE_ERROR)
        try:
            alert_id = next((e["id"] for e in list(ctx.emitted) if e["type"].startswith("alert.")), None)
            if alert_id is not None:
                res["alert_id"] = alert_id
            self._publish_login(req, res)
        except Exception:
            log.exception("auth check failed closed while publishing the decision")
            return dict(ENGINE_ERROR)
        return res

    def _auth_sync(self, req: dict, ctx: RuleContext) -> dict:
        decisions = []
        for rule in self.rules:
            d = self._call(rule, ctx, "on_auth_check", req)
            if isinstance(d, Decision):
                decisions.append(d)
            elif d is not None:  # a wrong return type is a rule bug: reported, no opinion (same as raising)
                self._rule_error(rule, TypeError(f"on_auth_check returned {type(d).__name__}, not Decision"))
        for kind in ("deny", "allow"):
            first = next((d for d in decisions if d.decision == kind), None)
            if first is not None:
                return {"decision": kind, "reason": first.reason}
        return {"decision": "allow", "reason": "no rule objected"}

    def _publish_login(self, req: dict, res: dict) -> None:
        user, ip, dec = req.get("user"), req.get("source_ip"), res["decision"]
        login = self.rt.bus.publish(make_event(
            "auth.login", severity="info" if dec == "allow" else "medium", source="engine", host=req.get("host_hint"),
            title=f"Login {dec}: {user} from {ip}",
            data={"user": user, "source_ip": ip, "kind": req.get("kind"), "decision": dec, "reason": res["reason"]},
            clock=self.rt.clock))
        if dec == "deny":
            self.rt.bus.publish(make_event(
                "response.deny_login", severity="medium", source="engine", title=f"Login denied: {user} from {ip}",
                data={"user": user, "source_ip": ip, "reason": res["reason"], "csf": ["RS.MI-01"]},
                related=[login["id"]], clock=self.rt.clock))

    def _call(self, rule: Rule, ctx: RuleContext, method: str, arg):
        with self._lock:
            ctx.rule = rule
            try:
                return getattr(rule, method)(arg, self.rt.state, ctx)
            except Exception as e:
                self._rule_error(rule, e)
                return None

    def _rule_error(self, rule: Rule, e: Exception) -> None:
        try:
            with self._lock:
                name, err, now = rule.name, str(e), self.rt.clock()
                last = self._errors.get((name, err))
                if last is not None and now - last < ERROR_THROTTLE_S:
                    return
                self._errors[(name, err)] = now
            log.error("rule %s crashed", name, exc_info=e)
            self.rt.bus.publish(make_event(
                "system.rule_error", severity="medium", source="engine", title=f"Rule {name} crashed: {type(e).__name__}",
                data={"rule": name, "error": err}, clock=self.rt.clock))
        except Exception:
            log.exception("engine: could not report a rule error")
