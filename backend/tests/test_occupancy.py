import pytest

from bvl.sensing.occupancy import OccupancyTracker, ZoneEvent

ZONES = ["door", "desk", "workbench", "rack"]
DESK = {"desk": 0.9}


def at_desk_until_15():
    occ = OccupancyTracker(ZONES)
    occ.on_cross("in", 0)
    events = []
    for k in range(51):
        events += occ.update("desk", DESK, round(10.0 + 0.1 * k, 3))
    assert events == [ZoneEvent("zone.enter", "desk", {"confidence": 0.9})]
    assert occ.update(None, {}, 15.1) == []
    return occ


def test_a_count_never_negative():
    occ = OccupancyTracker(ZONES)
    occ.on_cross("in", 0)
    assert occ.count == 1
    occ.on_cross("out", 1)
    occ.on_cross("out", 1)
    assert occ.count == 0


def test_b_enter():
    occ = OccupancyTracker(ZONES)
    occ.on_cross("in", 0)
    ev = occ.update("desk", DESK, 10)
    assert ev == [ZoneEvent("zone.enter", "desk", {"confidence": 0.9})]
    assert occ.zone_states(10)["desk"]["occupied"] is True


def test_c_presumed():
    occ = at_desk_until_15()
    st = occ.zone_states(15.1)["desk"]
    assert st["occupied"] is False
    assert st["presumed"] is True
    assert st["last_motion"] == pytest.approx(15.0)
    assert occ.body_in("desk", 15.1)


def test_d_presume_expires():
    occ = at_desk_until_15()
    assert occ.update(None, {}, 134.9) == []
    assert occ.update(None, {}, 135.0) == []
    ev = occ.update(None, {}, 135.1)
    assert ev == [ZoneEvent("zone.exit", "desk", {"duration_s": 125.1})]


def test_e_move_zone():
    occ = at_desk_until_15()
    ev = occ.update("workbench", {"workbench": 0.8}, 20)
    assert ev == [ZoneEvent("zone.exit", "desk", {"duration_s": 10.0}),
                  ZoneEvent("zone.enter", "workbench", {"confidence": 0.8})]
    assert occ.zone_states(20)["desk"]["presumed"] is False


def test_f_out_clears_presumed():
    occ = at_desk_until_15()
    ev = occ.on_cross("out", 30)
    assert occ.count == 0
    assert ev == [ZoneEvent("zone.exit", "desk", {"duration_s": 20.0})]
    assert occ.zone_states(30)["desk"]["presumed"] is False


def test_g_motion_without_count():
    occ = OccupancyTracker(ZONES)
    assert occ.update("desk", DESK, 10) == [ZoneEvent("zone.enter", "desk", {"confidence": 0.9})]
    ev = occ.update(None, {}, 10.1)
    assert ev == [ZoneEvent("zone.exit", "desk", {"duration_s": 0.1})]
    assert occ.zone_states(10.1)["desk"]["presumed"] is False


def test_h_reset():
    occ = at_desk_until_15()
    ev = occ.reset(16)
    assert occ.count == 0
    assert [e.type for e in ev] == ["zone.exit"]


def test_i_last_motion_none():
    occ = OccupancyTracker(ZONES)
    states = occ.zone_states(0)
    assert all(s["last_motion"] is None for s in states.values())
    assert set(states["rack"]) == {"occupied", "presumed", "last_motion", "score"}
