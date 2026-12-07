import asyncio
from pathlib import Path

from app import create_app
from bvl.core.bus import EventBus
from bvl.core.engine import Rule, RuleContext, RuleEngine
from bvl.core.events import make_event
from bvl.core.runtime import Runtime
from bvl.core.state import RoomState

class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make(*rules, rules_cfg=None):
    clock = Clock()
    rt = Runtime(root=Path("."), token="t", salt="s", room_cfg={}, rules_cfg=rules_cfg or {},
                 bus=EventBus(clock=clock), state=RoomState({}, clock=clock), clock=clock)
    return RuleEngine(rt, list(rules)), rt


def ev(rt, type_, **kw):
    return make_event(type_, source="t", title="x", clock=rt.clock, **kw)


def of(rt, type_):
    return [e for e in rt.bus.since(0, limit=5000) if e["type"] == type_]


class Seen(Rule):
    def __init__(self, name, subscribes):
        self.name, self.subscribes, self.got = name, subscribes, []

    def on_event(self, ev, st, ctx):
        self.got.append(ev["type"])


class Boom(Rule):
    name = "boom"
    subscribes = ("zone.enter",)

    def on_event(self, *args):
        raise RuntimeError("kaput")

    on_tick = on_event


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


def test_h_prefix_and_exact_routing():
    rules = [Seen("pre", ("alert.",)), Seen("exact", ("alert.ghost",)), Seen("nodot", ("alert",)), Seen("none", ())]
    engine, rt = make(*rules)
    engine.handle(ev(rt, "alert.ghost", severity="high", data={"explanation": "e", "response": "r", "csf": ["x"]}))
    engine.handle(ev(rt, "alert.tailgate"))
    engine.handle(ev(rt, "zone.enter"))
    assert [r.got for r in rules] == [["alert.ghost", "alert.tailgate"], ["alert.ghost"], [], []]


def test_context_recent_config():
    engine, rt = make(rules_cfg={"tamper": {"limits": [1]}})
    ctx = RuleContext(engine)
    ctx.rule = Rule()
    cfg = ctx.config("tamper")
    cfg["limits"].append(2)
    assert rt.rules_cfg == {"tamper": {"limits": [1]}} and ctx.config("missing") == {}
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
    from bvl.rules.tamper import TamperRule

    engine, rt = make(TamperRule(), rules_cfg={"tamper": {"silent_s": 2.0}})
    rt.state.set_sensing_fragment({"sensing": "ok", "nodes": {"0": {"last_seen": 990.0}, "1": {"last_seen": 990.0}}})
    engine.tick(rt.clock.t)
    engine.tick(rt.clock.t)  # cooldown: no second round of alerts
    assert of(rt, "system.rule_error") == []
    assert len(of(rt, "alert.node_offline")) == 2
    [blind] = of(rt, "alert.sensing_blinded")
    assert blind["source"] == "rule:tamper" and blind["related"] == [e["id"] for e in of(rt, "alert.node_offline")]
    assert rt.state.snapshot()["sensing"] == "blinded"
