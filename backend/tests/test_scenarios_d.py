"""Role D scenarios (card D3.3): canonical sequences and what sim.py really injects, run through D's rules."""
from fakes_d import FakeCtx, FakeState

from bvl.core.sim import SCENARIOS
from bvl.rules.badge_vs_body import BadgeVsBodyRule

CFG = {"badge_vs_body": {"badge_window_s": 10, "tailgate_window_s": 8}}
ANA = {"holder": "Ana", "authorized": True, "uid_hash": "29d6b821", "known": True}


def cross(conf, occ):
    return {"direction": "in", "confidence": conf, "occupancy_after": occ}


# (t, type, zone, host, data): the card's canonical table
CANON = {
    "normal": [(0, "badge.swipe", "door", None, ANA),
               (2, "door.cross", "door", None, cross(0.9, 1)),
               (5, "zone.enter", "desk", None, {"confidence": 0.8})],
    "tailgate": [(0, "badge.swipe", "door", None, ANA),
                 (2, "door.cross", "door", None, cross(0.9, 1)),
                 (4, "door.cross", "door", None, cross(0.8, 2))],
    "ghost": [(0, "door.cross", "door", None, cross(0.8, 1)),
              (2, "zone.enter", "desk", None, {"confidence": 0.8})],
}


def run(steps):
    rule = BadgeVsBodyRule()
    st, ctx = FakeState(), FakeCtx(cfg=CFG)
    for t, typ, zone, host, data in steps:
        ctx.feed(rule, st, typ, at=t, zone=zone, host=host, data=data)
        # state change the sim applies, after feeding the event
        if typ == "door.cross" and data.get("direction") == "in":
            st.occupancy += 1
        elif typ == "zone.enter":
            st.occupied.add(zone)
    return ctx


def sim_steps(name):
    """What sim.py injects for a scenario, in the same tuple shape (non-event steps skipped)."""
    out = []
    for s in SCENARIOS[name]["steps"]:
        if s["kind"] != "event":
            continue
        e = s["event"]
        out.append((s["at"], e["type"], e.get("zone"), e.get("host"), e.get("data") or {}))
    return out


def types(ctx):
    return [a["type"] for a in ctx.alerts]


def test_normal_no_alerts():
    ctx = run(CANON["normal"])
    assert types(ctx) == []


def test_tailgate_only_tailgate_alert():
    ctx = run(CANON["tailgate"])
    assert types(ctx) == ["alert.tailgate"]


def test_ghost_entry_without_badge():
    assert types(run(CANON["ghost"])) == ["alert.ghost"]


def test_sim_py_scenarios_give_same_outcomes():
    """sim.py differs from the card's table in timing/labels only; the rule outcome must be the same."""
    assert types(run(sim_steps("normal"))) == []
    assert types(run(sim_steps("tailgate"))) == ["alert.tailgate"]
    assert types(run(sim_steps("ghost"))) == ["alert.ghost"]
