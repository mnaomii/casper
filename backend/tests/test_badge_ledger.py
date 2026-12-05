import pytest
from fakes_d import T0, FakeCtx, FakeState

from bvl.rules.badge_vs_body import BadgeLedger


def test_add_and_inside():
    lg = BadgeLedger()
    lg.add("Ana")
    lg.add("unknown")
    assert lg.inside() == ["Ana", "unknown"]
    assert lg.has_unbadged_inside() is True


def test_remove_one_is_fifo():
    lg = BadgeLedger()
    lg.add("Ana")
    lg.add("unknown")
    lg.remove_one()
    assert lg.inside() == ["unknown"]


def test_reset():
    lg = BadgeLedger()
    lg.add("unknown")
    lg.reset()
    assert lg.inside() == []
    assert lg.has_unbadged_inside() is False


def test_remove_one_empty_is_noop():
    BadgeLedger().remove_one()


def test_inside_returns_copy():
    lg = BadgeLedger()
    lg.add("Ana")
    lg.inside().append("x")
    assert lg.inside() == ["Ana"]


class _Dummy:
    def __init__(self):
        self.seen = []

    def on_event(self, ev, st, ctx):
        self.seen.append(ev)

    def on_tick(self, now, st, ctx):
        self.seen.append(now)


def test_cooldown():
    ctx = FakeCtx()
    assert ctx.cooldown("k", 10) is True
    assert ctx.cooldown("k", 10) is False
    ctx.t += 11
    assert ctx.cooldown("k", 10) is True


def test_feed_records_event():
    ctx, rule = FakeCtx(), _Dummy()
    ev = ctx.feed(rule, FakeState(), "badge.swipe", at=5, host="h", zone="z", data={"a": 1})
    assert ev["ts"] == T0 + 5
    assert ev["id"] == "e_000000000001"
    assert ctx.events == [ev] and rule.seen == [ev]
    assert ctx.now() == T0 + 5


def test_tick_sets_time():
    ctx, rule = FakeCtx(), _Dummy()
    ctx.tick(rule, FakeState(), 7)
    assert rule.seen == [T0 + 7]


def test_state_is_per_instance():
    a, b = FakeState(occupied=["z"]), FakeState()
    a.extras["x"] = 1
    assert a.body_in("z") and b.zone_empty("z") and b.extras == {}


def test_config_is_copy():
    ctx = FakeCtx({"r": {"a": 1}})
    ctx.config("r")["a"] = 2
    assert ctx.config("r") == {"a": 1}
    assert ctx.config("missing") == {}


def test_recent_with_data_filter():
    ctx, rule = FakeCtx(), _Dummy()
    ctx.feed(rule, FakeState(), "door.cross", at=0, data={"dir": "in"})
    ctx.feed(rule, FakeState(), "door.cross", at=1, data={"dir": "out"})
    ctx.feed(rule, FakeState(), "usb.inserted", at=2)
    assert len(ctx.recent("door.", 10)) == 2
    assert [e["data"]["dir"] for e in ctx.recent("door.", 10, data__dir="in")] == ["in"]
    ctx.t = T0 + 100
    assert ctx.recent("door.", 10) == []


def test_alert_merges_and_validates_csf():
    ctx = FakeCtx()
    ev = ctx.alert("alert.x", severity="high", title="t", explanation="e", response="r", csf=["DE.CM-01"])
    assert ev["data"]["explanation"] == "e" and ev["data"]["csf"] == ["DE.CM-01"]
    assert ctx.alerts == [ev] and ctx.events == [ev]
    with pytest.raises(ValueError):
        ctx.alert("alert.x", severity="high", title="t", explanation="e", response="r", csf=["NOPE.XX-99"])


def test_emit_and_command():
    ctx = FakeCtx()
    ev = ctx.emit("zone.enter", zone="z")
    assert ctx.emitted == [ev] and ev["severity"] == "info" and ev["related"] == []
    assert ctx.command("h", "isolate") == "c_1"
    assert ctx.command("h", "isolate") == "c_2"
    assert ctx.commands == [("h", "isolate"), ("h", "isolate")]
