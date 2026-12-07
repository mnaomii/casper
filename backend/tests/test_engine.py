import asyncio
import time
from pathlib import Path

import pytest

from app import create_app
from bvl.core.bus import EventBus
from bvl.core.engine import Decision, Rule, RuleContext, RuleEngine
from bvl.core.events import make_event
from bvl.core.runtime import Runtime
from bvl.core.state import RoomState

REQ = {"user": "ana", "source_ip": "192.168.43.23", "kind": "web", "host_hint": "DESK-01"}
DENY_ERROR = {"decision": "deny", "reason": "policy engine error"}


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make(*rules, rules_cfg=None):
    clock = Clock()
    rt = Runtime(root=Path("."), token="t", salt="s", room_cfg={}, hosts_cfg={}, rules_cfg=rules_cfg or {},
                 bus=EventBus(clock=clock), state=RoomState({}, {}, clock=clock), clock=clock)
    return RuleEngine(rt, list(rules)), rt


def ev(rt, type_, **kw):
    return make_event(type_, source="t", title="x", clock=rt.clock, **kw)


def of(rt, type_):
    return [e for e in rt.bus.since(0, limit=5000) if e["type"] == type_]


def auth(engine, req=REQ):
    return asyncio.run(engine.auth_check(req))


class Seen(Rule):
    def __init__(self, name, subscribes):
        self.name, self.subscribes, self.got = name, subscribes, []

    def on_event(self, ev, st, ctx):
        self.got.append(ev["type"])


class Fixed(Rule):
    def __init__(self, i, d):
        self.name, self.d = f"fixed{i}", d

    def on_auth_check(self, req, st, ctx):
        return self.d


class Boom(Rule):
    name = "boom"
    subscribes = ("zone.enter",)

    def on_event(self, *args):
        raise RuntimeError("kaput")

    on_tick = on_auth_check = on_event


class Ghost(Rule):
    name = "ghost"
    subscribes = ("zone.",)

    def on_event(self, ev, st, ctx):
        ctx.alert("alert.ghost", severity="high", title="Ghost in desk", explanation="Motion with nobody badged in.",
                  response="alert only", csf=["DE.CM-02"], zone=ev["zone"], related=[ev["id"]])


def test_a_rule_alert_lands_on_bus_with_explanation_and_related_layer():
    engine, rt = make(Ghost())
    z = rt.bus.publish(ev(rt, "zone.enter", zone="desk"))
    engine.handle(z)
    [a] = of(rt, "alert.ghost")
    assert a["data"] == {"explanation": "Motion with nobody badged in.", "response": "alert only", "csf": ["DE.CM-02"]}
    assert a["source"] == "rule:ghost" and a["layer"] == "physical" and a["related"] == [z["id"]]
    assert a["ts"] == rt.clock.t and a["severity"] == "high"


def test_alert_checks_type_and_severity():
    class Bad(Rule):
        name = "bad"
        subscribes = ("zone.enter",)

        def __init__(self, kind):
            self.kind = kind

        def on_event(self, ev, st, ctx):
            ctx.alert(self.kind, severity="low" if self.kind == "alert.x" else "high", title="t", explanation="e",
                      response="r", csf=["DE.CM-02"])

    engine, rt = make(Bad("zone.weird"), Bad("alert.x"))
    engine.handle(ev(rt, "zone.enter"))
    assert of(rt, "alert.x") == [] and of(rt, "zone.weird") == []
    assert len(of(rt, "system.rule_error")) == 2


def test_b_cooldown_with_fake_clock():
    class CD(Rule):
        name = "cd"
        out: list = []

        def on_tick(self, now, st, ctx):
            self.out.append((ctx.cooldown("k", 30), ctx.now()))

    engine, rt = make(CD())
    for dt in (0, 1, 30):
        rt.clock.t += dt
        engine.tick(rt.clock.t)
    assert CD.out == [(True, 1000.0), (False, 1001.0), (True, 1031.0)]


def test_c_crashing_rule_reported_once_and_others_still_run():
    seen = Seen("seen", ("zone.enter",))
    engine, rt = make(Boom(), seen)
    z = ev(rt, "zone.enter")
    engine.handle(z)
    engine.handle(z)
    [err] = of(rt, "system.rule_error")
    assert err["data"] == {"rule": "boom", "error": "kaput"}
    assert err["severity"] == "medium" and err["source"] == "engine" and err["title"].startswith("Rule boom crashed")
    assert seen.got == ["zone.enter", "zone.enter"]
    rt.clock.t += 5
    engine.handle(z)
    engine.tick(rt.clock.t)  # same (rule, error) within 5 s of the second report: throttled
    assert len(of(rt, "system.rule_error")) == 2


def test_d_auth_merge():
    allow, deny = Decision("allow", "a"), Decision("deny", "d")
    cases = [
        ([None, allow, deny], {"decision": "deny", "reason": "d"}),
        ([allow, None], {"decision": "allow", "reason": "a"}),
        ([None], {"decision": "allow", "reason": "no rule objected"}),
        ([Decision("deny", "first"), Decision("deny", "second"), allow], {"decision": "deny", "reason": "first"}),
    ]
    for ds, want in cases:
        assert auth(make(*(Fixed(i, d) for i, d in enumerate(ds)))[0]) == want


def test_d_rule_error_in_auth_is_no_opinion():
    engine, rt = make(Boom(), Fixed(1, None), Fixed(2, "deny"))  # raises; no opinion; wrong return type
    assert auth(engine) == {"decision": "allow", "reason": "no rule objected"}
    assert sorted(e["data"]["rule"] for e in of(rt, "system.rule_error")) == ["boom", "fixed2"]
    engine, _ = make(Boom(), Fixed(1, Decision("deny", "d")))
    assert auth(engine) == {"decision": "deny", "reason": "d"}
    with pytest.raises(ValueError):
        Decision("maybe", "x")


def test_e_slow_rule_fails_closed_within_timeout():
    class Slow(Rule):
        name = "slow"

        def on_auth_check(self, req, st, ctx):
            time.sleep(0.5)
            return Decision("allow", "late")

    engine, rt = make(Slow())

    async def go():
        t0 = time.perf_counter()
        res = await engine.auth_check(REQ)
        return res, time.perf_counter() - t0

    res, took = asyncio.run(go())
    assert res == DENY_ERROR and took < 0.4
    assert [e["data"]["decision"] for e in of(rt, "auth.login")] == ["deny"]


def test_engine_error_fails_closed():
    engine, rt = make(Fixed(0, Decision("allow", "a")))
    engine._auth_sync = lambda req, ctx: 1 / 0
    assert auth(engine) == DENY_ERROR
    assert auth(make(Fixed(0, Decision("allow", "a")))[0], req=None) == DENY_ERROR  # bad request: never raises


def test_f_deny_publishes_login_and_deny_response():
    engine, rt = make(Fixed(0, Decision("deny", "No one is physically at the desk")))
    auth(engine)
    [login] = of(rt, "auth.login")
    assert login["data"] == {"user": "ana", "source_ip": "192.168.43.23", "kind": "web", "decision": "deny",
                             "reason": "No one is physically at the desk"}
    assert login["severity"] == "medium" and login["host"] == "DESK-01" and login["source"] == "engine"
    assert login["title"] == "Login deny: ana from 192.168.43.23"
    [resp] = of(rt, "response.deny_login")
    assert resp["data"] == {"user": "ana", "source_ip": "192.168.43.23", "reason": "No one is physically at the desk",
                            "csf": ["RS.MI-01"]}
    assert resp["related"] == [login["id"]] and resp["severity"] == "medium"
    engine, rt = make()
    auth(engine)
    assert of(rt, "auth.login")[0]["severity"] == "info" and of(rt, "response.deny_login") == []


def test_g_alert_during_auth_check_sets_alert_id():
    class Alerting(Rule):
        name = "login_vs_body"

        def on_auth_check(self, req, st, ctx):
            ctx.emit("auth.verified", severity="info", title="not an alert", data={"user": req["user"]})
            ctx.alert("alert.login_no_body", severity="high", title="Login with nobody at desk",
                      explanation="Nobody is at the desk.", response="login denied", csf=["PR.AA-03"])
            return Decision("deny", "nobody at desk")

    engine, rt = make(Alerting())
    res = auth(engine)
    assert res["decision"] == "deny" and res["alert_id"] == of(rt, "alert.login_no_body")[0]["id"]
    assert "alert_id" not in auth(make()[0])


def test_h_prefix_and_exact_routing():
    rules = [Seen("pre", ("alert.",)), Seen("exact", ("alert.ghost",)), Seen("nodot", ("alert",)), Seen("none", ())]
    engine, rt = make(*rules)
    engine.handle(ev(rt, "alert.ghost", severity="high", data={"explanation": "e", "response": "r", "csf": ["x"]}))
    engine.handle(ev(rt, "alert.tailgate"))
    engine.handle(ev(rt, "zone.enter"))
    assert [r.got for r in rules] == [["alert.ghost", "alert.tailgate"], ["alert.ghost"], [], []]


def test_context_command_recent_config():
    calls = []

    class Hub:
        def send_command(self, host, cmd, args, reason):
            calls.append((host, cmd, args, reason))
            return "c_1"

    engine, rt = make(rules_cfg={"bruteforce": {"limits": [1]}})
    ctx = RuleContext(engine)
    ctx.rule = Rule()
    assert ctx.command("DESK-01", "lock") == ""
    [f] = of(rt, "response.failed")
    assert f["data"] == {"cmd": "lock", "host": "DESK-01", "error": "no agent hub"}
    rt.hub = Hub()
    assert ctx.command("DESK-01", "lock", {"x": 1}, "why") == "c_1" and calls == [("DESK-01", "lock", {"x": 1}, "why")]
    cfg = ctx.config("bruteforce")
    cfg["limits"].append(2)
    assert rt.rules_cfg == {"bruteforce": {"limits": [1]}} and ctx.config("missing") == {}
    rt.bus.publish(ev(rt, "badge.swipe", data={"authorized": True}))
    rt.clock.t += 20
    assert ctx.recent("badge.", 30, data__authorized=True) and ctx.recent("badge.", 10) == []


def test_run_consumes_bus_queue_and_survives_errors():
    seen = Seen("seen", ("zone.enter",))
    engine, rt = make(Boom(), seen)

    async def go():
        rt.bus.loop = asyncio.get_running_loop()
        rt.bus.attach_engine_queue(engine.queue)
        task = asyncio.create_task(engine.run())
        engine.queue.put_nowait({})  # malformed: engine-level error, logged
        rt.bus.publish(ev(rt, "zone.enter"))
        for _ in range(20):
            await asyncio.sleep(0)
        alive = not task.done()
        task.cancel()
        return alive

    assert asyncio.run(go()) and seen.got == ["zone.enter"]


def test_app_wires_engine(tmp_path):
    rt = create_app(root=tmp_path, start_background=False).state.rt
    assert isinstance(rt.engine, RuleEngine) and rt.bus._engine_q is rt.engine.queue


def test_existing_rules_run_on_engine():
    from bvl.rules import c_common
    from bvl.rules.tamper import TamperRule

    assert c_common.Rule is Rule and c_common.Decision is Decision
    engine, rt = make(TamperRule(), rules_cfg={"tamper": {"silent_s": 2.0}})
    rt.state.set_sensing_fragment({"sensing": "ok", "nodes": {"0": {"last_seen": 990.0}, "1": {"last_seen": 990.0}}})
    engine.tick(rt.clock.t)
    engine.tick(rt.clock.t)  # cooldown: no second round of alerts
    assert of(rt, "system.rule_error") == []
    assert len(of(rt, "alert.node_offline")) == 2
    [blind] = of(rt, "alert.sensing_blinded")
    assert blind["source"] == "rule:tamper" and blind["related"] == [e["id"] for e in of(rt, "alert.node_offline")]
    assert rt.state.snapshot()["sensing"] == "blinded"
