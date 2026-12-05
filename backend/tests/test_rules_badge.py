"""BadgeVsBodyRule: tailgate, ghost and ledger upkeep (card D2.3)."""
from fakes_d import FakeCtx, FakeState

from bvl.rules.badge_vs_body import BadgeLedger, BadgeVsBodyRule

CFG = {"badge_vs_body": {"badge_window_s": 10, "tailgate_window_s": 8, "cooldown_s": 15}}
ANA = {"holder": "Ana", "authorized": True, "uid_hash": "29d6b821", "known": True}
IN = {"direction": "in"}
OUT = {"direction": "out"}


def setup():
    return BadgeVsBodyRule(), FakeState(), FakeCtx(cfg=CFG)


def types(ctx):
    return [a["type"] for a in ctx.alerts]


def swipe(ctx, rule, st, at=0, data=ANA):
    return ctx.feed(rule, st, "badge.swipe", at=at, zone="door", data=data)


def cross(ctx, rule, st, at, data=IN):
    return ctx.feed(rule, st, "door.cross", at=at, zone="door", data=data)


def zone(ctx, rule, st, at):
    return ctx.feed(rule, st, "zone.enter", at=at, zone="desk")


def ticks(ctx, rule, st, start, end, step=0.5):
    t = start
    while t <= end + 1e-9:
        ctx.tick(rule, st, t)
        t += step


def test_normal_entry_no_alerts():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    ledger = st.extras["badge_ledger"]
    assert isinstance(ledger, BadgeLedger)
    cross(ctx, rule, st, 2)
    st.occupancy = 1
    zone(ctx, rule, st, 5)
    ticks(ctx, rule, st, 5, 10)
    assert ctx.alerts == []
    assert ledger.inside() == ["Ana"]


def test_tailgate_two_crossings():
    rule, st, ctx = setup()
    sw = swipe(ctx, rule, st)
    ledger = st.extras["badge_ledger"]
    c1 = cross(ctx, rule, st, 2)
    c2 = cross(ctx, rule, st, 4)
    assert types(ctx) == ["alert.tailgate"]
    a = ctx.alerts[0]
    assert a["severity"] == "high"
    assert a["related"] == [sw["id"], c1["id"], c2["id"]]
    assert a["data"]["explanation"] == "One badge (Ana) opened the door but two people entered."
    assert a["data"]["csf"] == ["PR.AA-06", "DE.CM-02", "DE.AE-03"]
    assert a["data"]["holder"] == "Ana" and a["data"]["people"] == 2
    assert a["title"] == "Tailgating at the door" and a["zone"] == "door"
    assert ledger.inside() == ["Ana", "unknown"]
    cross(ctx, rule, st, 5)
    assert types(ctx) == ["alert.tailgate"]  # cooldown
    assert ledger.inside() == ["Ana", "unknown", "unknown"]


def test_tailgate_long_crossing():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    cross(ctx, rule, st, 2, {"direction": "in", "long_crossing": True})
    assert types(ctx) == ["alert.tailgate"]
    assert st.extras["badge_ledger"].inside() == ["Ana", "unknown"]


def test_late_second_entry_is_known_gap():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    cross(ctx, rule, st, 2)
    cross(ctx, rule, st, 9.5)
    assert ctx.alerts == []
    assert st.extras["badge_ledger"].inside() == ["Ana", "unknown"]


def test_ghost_via_door():
    rule, st, ctx = setup()
    c = cross(ctx, rule, st, 0)
    ledger = st.extras["badge_ledger"]
    assert types(ctx) == ["alert.ghost"]
    a = ctx.alerts[0]
    assert a["severity"] == "high"
    assert a["data"]["explanation"] == "Someone entered without badging in."
    assert a["data"]["via"] == "door"
    assert a["related"] == [c["id"]]
    assert a["title"] == "Entry without badge"
    assert ledger.has_unbadged_inside() is True
    cross(ctx, rule, st, 20, OUT)
    assert ledger.inside() == []


def test_ghost_stale_swipe():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    cross(ctx, rule, st, 11)
    assert types(ctx) == ["alert.ghost"]


def test_ghost_via_zone():
    rule, st, ctx = setup()
    st.occupancy = 0
    z = zone(ctx, rule, st, 0)
    ctx.tick(rule, st, 1.9)
    assert ctx.alerts == []
    ctx.tick(rule, st, 2.0)
    assert types(ctx) == ["alert.ghost"]
    assert ctx.alerts[0]["data"]["via"] == "zone"
    assert ctx.alerts[0]["related"] == [z["id"]]
    cross(ctx, rule, st, 3)
    ticks(ctx, rule, st, 3, 6)
    assert types(ctx) == ["alert.ghost"]
    assert st.extras["badge_ledger"].inside() == ["unknown"]


def test_zone_before_door_badged():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    st.occupancy = 0
    zone(ctx, rule, st, 1.5)
    cross(ctx, rule, st, 2)
    ticks(ctx, rule, st, 2, 5)
    assert ctx.alerts == []
    assert st.extras["badge_ledger"].inside() == ["Ana"]


def test_zone_before_door_no_badge():
    rule, st, ctx = setup()
    zone(ctx, rule, st, 0)
    cross(ctx, rule, st, 0.8)
    ticks(ctx, rule, st, 1, 3)
    assert types(ctx) == ["alert.ghost"]
    assert ctx.alerts[0]["data"]["via"] == "door"
    assert st.extras["badge_ledger"].inside() == ["unknown"]


def test_tailgate_with_zone_first():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    zone(ctx, rule, st, 1)
    cross(ctx, rule, st, 2)
    cross(ctx, rule, st, 4)
    ticks(ctx, rule, st, 4, 8)
    assert types(ctx) == ["alert.tailgate"]
    assert st.extras["badge_ledger"].inside() == ["Ana", "unknown"]


def test_denied_badge_gives_no_credit():
    rule, st, ctx = setup()
    swipe(ctx, rule, st, data={"holder": "Bob", "authorized": False, "uid_hash": "deadbeef", "known": True})
    assert types(ctx) == ["alert.badge_denied"]
    cross(ctx, rule, st, 2)
    assert types(ctx) == ["alert.badge_denied", "alert.ghost"]


def test_ghost_cooldown():
    rule, st, ctx = setup()
    cross(ctx, rule, st, 0)
    cross(ctx, rule, st, 5, OUT)
    cross(ctx, rule, st, 10)
    assert types(ctx) == ["alert.ghost"]
    cross(ctx, rule, st, 16)
    assert types(ctx) == ["alert.ghost", "alert.ghost"]


def test_ledger_reset_forgets_swipe_credit():
    rule, st, ctx = setup()
    swipe(ctx, rule, st)
    cross(ctx, rule, st, 1)
    cross(ctx, rule, st, 2)
    st.extras["badge_ledger"].reset()  # sim scenario start
    ctx._cooldowns.clear()
    cross(ctx, rule, st, 9.5)
    assert types(ctx) == ["alert.tailgate", "alert.ghost"]


def test_defaults_without_config():
    rule, st, ctx = BadgeVsBodyRule(), FakeState(), FakeCtx()
    swipe(ctx, rule, st)
    cross(ctx, rule, st, 2)
    cross(ctx, rule, st, 4)
    assert types(ctx) == ["alert.tailgate"]
