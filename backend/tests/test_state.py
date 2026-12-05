import json

from bvl.core.events import make_event
from bvl.core.state import RoomState

HOSTS = {"soc_ip": "10.0.0.1", "hosts": {"DESK-01": {"ip": "10.0.0.2", "zone": "desk", "users": ["ana"]},
                                         "ATTACKER": {"ip": "10.0.0.3"}}}


def ev(type_, **kw):
    return make_event(type_, source="test", title="t", **kw)


def sim_state():
    st = RoomState({}, HOSTS, clock=lambda: 5.0)
    st.set_mode("sim")
    return st


def test_sim_zone_enter_exit_and_body_in():
    st = sim_state()
    assert not st.body_in("desk") and st.zone_empty("desk")
    st.apply_event(ev("zone.enter", zone="desk"))
    z = st.snapshot()["zones"]["desk"]
    assert z["occupied"] and z["score"] == 1.0 and z["last_motion"] is not None and st.body_in("desk")
    st.apply_event(ev("zone.exit", zone="desk"))
    assert not st.body_in("desk") and st.snapshot()["zones"]["desk"]["score"] == 0.0
    assert not st.body_in(None) and not st.body_in("nope")


def test_live_ignores_zone_events():
    st = RoomState({}, HOSTS)
    st.apply_event(ev("zone.enter", zone="desk"))
    assert not st.body_in("desk")


def test_presumed_from_fragment_is_a_body():
    st = RoomState({}, HOSTS)
    assert st.snapshot()["sensing"] == "uncalibrated"
    st.set_sensing_fragment({"zones": {"desk": {"presumed": True}}, "sensing": "ok", "occupancy": 1})
    assert st.body_in("desk") and not st.body_in("rack")
    assert st.snapshot()["occupancy"] == 1


def test_door_cross_floors_at_zero():
    st = sim_state()
    st.apply_event(ev("door.cross", data={"direction": "out"}))
    assert st.snapshot()["occupancy"] == 0
    st.apply_event(ev("door.cross", data={"direction": "in"}))
    st.apply_event(ev("door.cross", data={"direction": "in"}))
    assert st.snapshot()["occupancy"] == 2
    st.apply_event(ev("door.cross", data={"occupancy_after": 5}))
    assert st.snapshot()["occupancy"] == 5


def test_zone_for():
    st = RoomState({}, HOSTS)
    assert st.zone_for("DESK-01") == "desk"
    assert st.zone_for(user="ana") == "desk"
    assert st.zone_for("ATTACKER") is None


def test_extras_persist_and_not_serialised():
    st = RoomState({}, HOSTS)
    st.extras.setdefault("ledger", object())
    assert "ledger" in st.extras and "extras" not in st.snapshot()
    json.dumps(st.snapshot())


def test_blinded_flag_live_and_sim():
    st = RoomState({}, HOSTS)
    st.set_sensing_fragment({"sensing": "ok"})
    st.extras["blinded"] = True
    assert st.snapshot()["sensing"] == "blinded"
    st.extras["blinded"] = False
    assert st.snapshot()["sensing"] == "ok"
    st.set_mode("sim")
    st.extras["blinded"] = True
    assert st.snapshot()["sensing"] == "blinded"
    st.extras["blinded"] = False
    assert st.snapshot()["sensing"] == "ok"


def test_always_events_and_snapshot_keys():
    st = RoomState({}, HOSTS)
    st.apply_event(ev("system.armed", data={"armed": True}))
    st.apply_event(ev("badge.swipe", data={"holder": "Ana", "authorized": True}))
    st.apply_event(ev("system.agent", host="DESK-01", data={"connected": True}))
    st.apply_event(ev("auth.lock", host="DESK-01"))
    snap = st.snapshot()
    assert snap["armed"] and snap["last_badge"]["holder"] == "Ana"
    assert snap["agents"]["DESK-01"] == {"connected": True, "locked": True, "isolated": False,
                                         "suspended_pids": []}
    st.apply_event(ev("auth.unlock", host="DESK-01"))
    assert not st.snapshot()["agents"]["DESK-01"]["locked"]
    assert list(snap) == ["ts", "mode", "armed", "sensing", "occupancy", "zones", "links", "nodes",
                          "agents", "calibration", "radio", "last_badge"]
    st.apply_event(ev("system.mode", data={"mode": "sim"}))
    assert st.mode == "sim"
    json.dumps(st.snapshot())


def test_reset_sim():
    st = sim_state()
    st.apply_event(ev("zone.enter", zone="desk"))
    st.apply_event(ev("door.cross", data={"direction": "in"}))
    st.apply_event(ev("alert.sensing_blinded", severity="high"))
    assert st.snapshot()["sensing"] == "blinded"
    st.reset_sim()
    snap = st.snapshot()
    assert snap["sensing"] == "ok" and snap["occupancy"] == 0 and not st.body_in("desk")


def test_occupancy_property_matches_snapshot():
    st = RoomState({}, HOSTS)
    assert st.occupancy == 0
    st.set_sensing_fragment({"sensing": "ok", "occupancy": 2})
    assert st.occupancy == 2 == st.snapshot()["occupancy"]
    st.set_mode("sim")
    st.apply_event(ev("door.cross", data={"direction": "in"}))
    assert st.occupancy == 1 == st.snapshot()["occupancy"]


def test_badge_vs_body_zone_enter_on_real_roomstate():
    """badge_vs_body reads st.occupancy; it used to crash with AttributeError on the real RoomState."""
    from fakes_d import FakeCtx

    from bvl.rules.badge_vs_body import BadgeVsBodyRule

    rule, st = BadgeVsBodyRule(), sim_state()
    ctx = FakeCtx(cfg={"badge_vs_body": {"badge_window_s": 10, "tailgate_window_s": 8, "cooldown_s": 15}})
    ctx.feed(rule, st, "zone.enter", at=0, zone="desk")
    ctx.tick(rule, st, 2.0)
    assert [a["type"] for a in ctx.alerts] == ["alert.ghost"]
