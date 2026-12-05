"""BadgeVsBodyRule: linger and after-hours (card D2.4)."""
import pytest
import yaml
from fakes_d import FakeCtx, FakeState

import bvl.rules.badge_vs_body as bvb
from bvl.rules.badge_vs_body import BadgeVsBodyRule

ANA = {"holder": "Ana", "authorized": True, "uid_hash": "29d6b821", "known": True}
BOGDAN = {"holder": "Bogdan", "authorized": True, "uid_hash": "11111111", "known": True}
IN = {"direction": "in"}
OUT = {"direction": "out"}


@pytest.fixture(autouse=True)
def badges(tmp_path, monkeypatch):
    p = tmp_path / "badges.yaml"
    p.write_text(yaml.safe_dump({"badges": [
        {"uid": "04A1B2C3", "holder": "Ana", "authorized": True, "zones": ["door", "desk"]},
        {"uid": "04D4E5F6", "holder": "Bogdan", "authorized": True, "zones": ["door", "desk", "rack"]},
    ]}))
    monkeypatch.setattr(bvb, "BADGES_PATH", p)


def setup(cfg=None):
    c = {"linger_s": 45}
    c.update(cfg or {})
    return BadgeVsBodyRule(), FakeState(), FakeCtx(cfg={"badge_vs_body": c})


def types(ctx):
    return [a["type"] for a in ctx.alerts]


def linger_setup(data=ANA):
    rule, st, ctx = setup()
    sw = ctx.feed(rule, st, "badge.swipe", at=0, zone="door", data=data)
    ze = ctx.feed(rule, st, "zone.enter", at=9, zone="rack")
    st.occupied = {"rack"}
    ctx.tick(rule, st, 10)
    return rule, st, ctx, sw, ze


def test_linger_fires_with_cooldown():
    rule, st, ctx, sw, ze = linger_setup()
    ctx.tick(rule, st, 55)
    assert ctx.alerts == []
    ctx.tick(rule, st, 55.2)
    assert types(ctx) == ["alert.linger"]
    a = ctx.alerts[0]
    assert a["severity"] == "medium"
    assert a["data"]["explanation"] == "Person in the restricted rack zone for 45 s without rack access."
    assert a["related"] == [sw["id"], ze["id"]]
    assert a["data"]["csf"] == ["DE.CM-02", "DE.CM-03"]
    ctx.tick(rule, st, 70)
    assert len(ctx.alerts) == 1
    ctx.tick(rule, st, 116)
    assert len(ctx.alerts) == 2


def test_authorized_for_rack_no_linger():
    rule, st, ctx, _, _ = linger_setup(BOGDAN)
    for t in (30, 55, 80, 100):
        ctx.tick(rule, st, t)
    assert ctx.alerts == []


def test_timer_resets_when_rack_empties():
    rule, st, ctx = setup()
    st.occupied = {"rack"}
    ctx.tick(rule, st, 10)
    ctx.tick(rule, st, 30)
    st.occupied = set()
    ctx.tick(rule, st, 35)
    st.occupied = {"rack"}
    ctx.tick(rule, st, 40)
    ctx.tick(rule, st, 80)
    assert ctx.alerts == []


def test_linger_without_swipe():
    rule, st, ctx = setup()
    st.occupancy = 1
    ze = ctx.feed(rule, st, "zone.enter", at=5, zone="rack")
    st.occupied = {"rack"}
    ctx.tick(rule, st, 10)
    ctx.tick(rule, st, 56)
    assert types(ctx) == ["alert.linger"]
    assert ctx.alerts[0]["related"] == [ze["id"]]


def test_linger_no_events_empty_related():
    rule, st, ctx = setup()
    st.occupied = {"rack"}
    ctx.tick(rule, st, 10)
    ctx.tick(rule, st, 56)
    assert ctx.alerts[0]["related"] == []


def test_after_hours_armed_after_swipe():
    rule, st, ctx = setup()
    st.armed = True
    ctx.feed(rule, st, "badge.swipe", at=0, zone="door", data=ANA)
    cr = ctx.feed(rule, st, "door.cross", at=2, zone="door", data=IN)
    assert types(ctx) == ["alert.after_hours"]
    a = ctx.alerts[0]
    assert a["severity"] == "high"
    assert a["data"]["explanation"] == "Movement in the lab while the alarm is armed."
    assert a["related"] == [cr["id"]]
    assert a["data"]["trigger"] == "door.cross"
    assert a["data"]["csf"] == ["PR.AA-06", "DE.CM-02", "DE.AE-03"]


def test_after_hours_ghost_first():
    rule, st, ctx = setup()
    st.armed = True
    ctx.feed(rule, st, "door.cross", at=0, zone="door", data=IN)
    assert types(ctx) == ["alert.ghost", "alert.after_hours"]


def test_not_armed_no_after_hours():
    rule, st, ctx = setup()
    st.occupancy = 1
    ctx.feed(rule, st, "zone.enter", at=0, zone="desk")
    assert "alert.after_hours" not in types(ctx)


def test_after_hours_config_forces():
    rule, st, ctx = setup({"after_hours": True})
    st.occupancy = 1
    ctx.feed(rule, st, "zone.enter", at=0, zone="desk")
    assert types(ctx) == ["alert.after_hours"]
    assert ctx.alerts[0]["zone"] == "desk"


def test_after_hours_cooldown():
    rule, st, ctx = setup()
    st.armed = True
    st.occupancy = 1
    for t in (0, 5):
        ctx.feed(rule, st, "zone.enter", at=t, zone="desk")
    assert types(ctx) == ["alert.after_hours"]
    ctx.feed(rule, st, "zone.enter", at=16, zone="desk")
    assert types(ctx) == ["alert.after_hours"] * 2


def test_after_hours_door_out_ignored():
    rule, st, ctx = setup()
    st.armed = True
    ctx.feed(rule, st, "door.cross", at=0, zone="door", data=OUT)
    assert ctx.alerts == []
