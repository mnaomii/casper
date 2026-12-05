"""ML9 intruder score (#383): scorer cases, decay, badge tracker, and the advisory live glue."""
import time
from pathlib import Path

import pytest
import yaml

from app import _tasks, create_app
from bvl.core.bus import EventBus
from bvl.core.events import make_event
from bvl.core.intruder_live import EVENT_TYPE, attach_intruder
from bvl.core.runtime import Runtime
from bvl.core.state import RoomState
from bvl.sensing.ml.intruder import (
    DEFAULTS,
    BadgeTracker,
    IntruderEvidence,
    IntruderMonitor,
    IntruderScorer,
    merge_config,
    ml_from_fragment,
)

ZONES = ("door", "desk", "workbench", "rack")
ROOM_YAML = Path(__file__).resolve().parents[2] / "config" / "room.yaml"


def zones(**kw):
    return {z: {"occupied": kw.get(z) == "o", "presumed": kw.get(z) == "p"} for z in ZONES}


def run(steps, *, until=40.0, cfg=None, anomaly=None):
    """Drive an IntruderMonitor at 10 Hz. ``steps``: {t: [("ev", type, data) | ("occ", n) | ("z", {...})]}.
    Returns ``[(t, result), ...]``."""
    m = IntruderMonitor(cfg)
    occ, zs, out = 0, zones(), []
    pending = sorted(steps.items())
    for k in range(int(until * 10) + 1):
        t = k / 10
        while pending and pending[0][0] <= t + 1e-9:
            for s in pending.pop(0)[1]:
                if s[0] == "ev":
                    m.on_event({"type": s[1], "ts": t, "data": s[2]})
                elif s[0] == "occ":
                    occ = s[1]
                else:
                    zs = zones(**s[1])
        res, _ = m.tick(t, occ, zs, anomaly_p=anomaly(t) if anomaly else None)
        out.append((t, res))
    return out


def at(trace, t):
    return next(r for tt, r in trace if tt >= t - 1e-9)


def cases(res):
    return {r["case"] for r in res["reasons"]}


SWIPE = ("ev", "badge.swipe", {"authorized": True, "holder": "Ana"})
DENIED = ("ev", "badge.swipe", {"authorized": False, "holder": "unknown"})
IN = ("ev", "door.cross", {"direction": "in"})
OUT = ("ev", "door.cross", {"direction": "out"})


# ---------------------------------------------------------------------- cases
def test_ghost_body_without_badge_scores_high():
    tr = run({3: [("z", {"door": "o"})], 4: [IN, ("occ", 1)], 6: [("z", {"workbench": "o"})]})
    r = at(tr, 10)
    assert r["level"] == "high" and r["score"] >= 0.85
    assert r["reasons"][0]["case"] == "ghost"
    assert "nobody badged in" in r["reasons"][0]["text"]


def test_denied_badge_is_not_a_badge():
    tr = run({1: [DENIED], 4: [IN, ("occ", 1)], 5: [("z", {"door": "o"})]})
    assert at(tr, 10)["level"] == "high" and "ghost" in cases(at(tr, 10))


def test_tailgate_two_bodies_one_swipe():
    tr = run({1: [SWIPE], 3: [("z", {"door": "o"})], 4: [IN, ("occ", 1)], 5: [IN, ("occ", 2)]})
    assert at(tr, 4.5)["level"] == "low"
    r = at(tr, 10)
    assert r["level"] == "high" and r["reasons"][0]["case"] == "excess"
    assert "tailgate" in r["reasons"][0]["text"]


def test_desk_body_nobody_badged():
    tr = run({3: [("z", {"desk": "p"})]})          # someone sitting still at the desk, door never saw them
    r = at(tr, 8)
    assert r["level"] == "high"
    assert r["reasons"][0]["case"] == "desk"


def test_anomaly_while_room_should_be_empty():
    tr = run({}, anomaly=lambda t: 1.0 if 5 <= t < 20 else 0.5)
    assert at(tr, 4)["level"] == "low"
    r = at(tr, 18)
    assert r["level"] == "high" and cases(r) == {"anomaly"}
    assert "odd behaviour" in r["reasons"][0]["text"]


def test_anomaly_ignored_when_someone_badged_in():
    tr = run({1: [SWIPE], 3: [IN, ("occ", 1), ("z", {"desk": "o"})]}, anomaly=lambda t: 1.0)
    assert max(r["score"] for t, r in tr if t > 3) < 0.4


def test_no_anomaly_model_works():
    assert IntruderScorer().update(0.0, IntruderEvidence())["score"] == 0.0


# ---------------------------------------------------------------------- normal use stays low
def test_authorised_entry_stays_low():
    tr = run({1: [SWIPE], 3: [("z", {"door": "o"})], 4: [IN, ("occ", 1)], 6: [("z", {"desk": "o"})],
              20: [("z", {"desk": "p"})], 30: [OUT, ("occ", 0), ("z", {})]})
    assert max(r["score"] for _, r in tr) < 0.2
    assert all(r["level"] == "low" for _, r in tr)


def test_authorised_entry_door_missed_stays_low():
    """The door detector misses the crossing: the swipe still explains the body, and the late ``in`` isn't counted twice."""
    tr = run({1: [SWIPE], 3: [("z", {"door": "o"})], 6: [("z", {"desk": "o"})], 15: [IN, ("occ", 1)]})
    assert max(r["score"] for _, r in tr) < 0.4


def test_body_seen_before_door_event_with_swipe_is_low():
    tr = run({0.5: [SWIPE], 1: [("z", {"door": "o"})], 3: [IN, ("occ", 1)]}, until=10)
    assert all(r["level"] == "low" for _, r in tr)


def test_long_crossing_alone_is_only_a_hint():
    tr = run({1: [SWIPE], 4: [("ev", "door.cross", {"direction": "in", "long_crossing": True}), ("occ", 1)]})
    r = at(tr, 10)
    assert r["level"] != "high" and "excess" in cases(r)


def test_ml_count_plugs_in_without_code_change():
    ev = IntruderEvidence(occupancy=1, badged_inside=1, ml_count=2, ml_count_p=0.9)
    s = IntruderScorer()
    s.update(0.0, ev)
    r = s.update(2.0, ev)
    assert r["level"] == "high" and r["reasons"][0]["case"] == "excess"


def test_ml_from_fragment():
    assert ml_from_fragment(None)["ml_count"] is None
    f = ml_from_fragment({"mode": "shadow", "presence": {"label": "empty", "p": 0.9, "used": False, "adopted": True},
                          "count": {"label": "2+", "p": 0.7, "adopted": True}})
    assert f["ml_presence_p"] == pytest.approx(0.1) and f["ml_count"] == 2 and f["ml_count_p"] == 0.7
    assert ml_from_fragment({"mode": "off", "count": {"label": "1", "p": 1}})["ml_count"] is None


# ---------------------------------------------------------------------- decay
def test_decays_when_evidence_goes_away():
    tr = run({3: [("z", {"door": "o"})], 4: [IN, ("occ", 1)], 15: [OUT, ("occ", 0), ("z", {})]}, until=60)
    assert at(tr, 14)["level"] == "high"
    fading = at(tr, 17)
    assert fading["reasons"] and all(r.get("fading") for r in fading["reasons"])
    assert at(tr, 40)["level"] == "low" and at(tr, 60)["score"] < 0.05


def test_tailgater_leaves_decays():
    tr = run({1: [SWIPE], 4: [IN, ("occ", 1)], 5: [IN, ("occ", 2)], 15: [OUT, ("occ", 1)]}, until=50)
    assert at(tr, 14)["level"] == "high"
    assert at(tr, 50)["level"] == "low"


def test_level_hysteresis_no_flapping():
    s = IntruderScorer({"rise_tau_s": 0, "decay_half_life_s": 0})
    levels = []
    for i, w in enumerate([1.0, 0.0, 1.0, 0.0]):  # one weak case flickering just around the threshold
        s.weights = {"ghost": 0.72 if w else 0.68, "excess": 0, "desk": 0, "anomaly": 0}
        levels.append(s.update(float(i), IntruderEvidence(occupancy=1))["level"])
    assert levels == ["high", "high", "high", "high"]


# ---------------------------------------------------------------------- tracker
def test_tracker_counts_and_resets():
    t = BadgeTracker()
    t.on_event({"type": "badge.swipe", "ts": 0.0, "data": {"authorized": True}})
    assert t.fresh == 1
    t.on_event({"type": "door.cross", "ts": 2.0, "data": {"direction": "in"}})
    t.on_event({"type": "door.cross", "ts": 3.0, "data": {"direction": "in"}})
    assert (t.badged, t.suspects, t.fresh) == (1, 1, 0)
    t.on_event({"type": "door.cross", "ts": 9.0, "data": {"direction": "out"}})
    assert (t.badged, t.suspects) == (1, 0)
    for k in range(50):
        t.tick(10 + k / 10, 0, 0)
    assert t.badged == 0
    t.on_event({"type": "badge.swipe", "ts": 20.0, "data": {"authorized": True}})
    t.on_event({"type": "system.mode", "ts": 21.0, "data": {"mode": "sim"}})
    assert t.fresh == 0


def test_config_merge_and_room_yaml_defaults():
    room = yaml.safe_load(ROOM_YAML.read_text(encoding="utf-8"))
    cfg = merge_config(room.get("ml_intruder"))
    assert cfg["mode"] == "off"                      # shipped off
    assert cfg["weights"] == DEFAULTS["weights"]     # yaml and code defaults agree
    assert merge_config({"mode": False})["mode"] == "off"   # unquoted YAML `off`
    assert merge_config({"weights": {"ghost": 0.5}})["weights"]["desk"] == DEFAULTS["weights"]["desk"]


def test_update_under_1ms():
    m = IntruderMonitor()
    zs = zones(desk="o")
    t0 = time.perf_counter()
    for k in range(2000):
        m.tick(k / 10, 1, zs, anomaly_p=0.5)
    assert (time.perf_counter() - t0) / 2000 < 1e-3


# ---------------------------------------------------------------------- live glue
class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make_rt(mode):
    clock = Clock()
    room = {"ml_intruder": {"mode": mode}} if mode is not None else {}
    bus = EventBus(clock=clock)
    state = RoomState({}, {}, clock=clock)
    bus.add_listener(state.apply_event)
    return Runtime(root=Path("."), token="t", salt="s", room_cfg=room, hosts_cfg={}, rules_cfg={}, bus=bus,
                   state=state, clock=clock)


def publish(rt, type_, **kw):
    return rt.bus.publish(make_event(type_, source="t", title="x", clock=rt.clock, **kw))


@pytest.mark.parametrize("mode", [None, "off", False, "bogus"])
def test_off_builds_nothing(mode):
    rt = make_rt(mode)
    before = dict(rt.state.snapshot(), ts=None)
    assert attach_intruder(rt) is None
    assert rt.bus._listeners == [rt.state.apply_event]
    assert "ml_intruder" not in rt.state.snapshot()
    assert dict(rt.state.snapshot(), ts=None) == before


def test_shadow_publishes_only_advisory_event():
    rt = make_rt("shadow")
    adv = attach_intruder(rt)
    assert adv is not None
    rt.state.set_sensing_fragment({"occupancy": 0, "zones": {}})
    for _ in range(20):
        rt.clock.t += 0.2
        adv.tick(rt.clock())
    assert rt.state.snapshot()["ml_intruder"]["level"] == "low"
    assert rt.bus.since(0) == []                     # no level change, no event
    publish(rt, "door.cross", zone="door", data={"direction": "in", "occupancy_after": 1})
    rt.state.set_sensing_fragment({"occupancy": 1, "zones": {"desk": {"occupied": True}}})
    for _ in range(30):
        rt.clock.t += 0.2
        adv.tick(rt.clock())
    snap = rt.state.snapshot()["ml_intruder"]
    assert snap["mode"] == "shadow" and snap["level"] == "high" and snap["reasons"]
    mine = [e for e in rt.bus.since(0) if e["source"] == "ml"]
    assert [e["type"] for e in mine] == [EVENT_TYPE, EVENT_TYPE]       # low->elevated, elevated->high
    assert [e["data"]["level"] for e in mine] == ["elevated", "high"]
    assert all(e["severity"] in ("info", "low") and e["data"]["advisory"] for e in mine)
    assert not any(e["type"].startswith("alert.") for e in rt.bus.since(0))
    rt.state.set_sensing_fragment({"occupancy": 0, "zones": {}})
    publish(rt, "door.cross", zone="door", data={"direction": "out", "occupancy_after": 0})
    for _ in range(200):
        rt.clock.t += 0.2
        adv.tick(rt.clock())
    assert rt.state.snapshot()["ml_intruder"]["level"] == "low"
    assert [e["data"]["level"] for e in rt.bus.since(0) if e["type"] == EVENT_TYPE][-1] == "low"
    assert not any(e["type"].startswith("alert.") for e in rt.bus.since(0))


def test_app_off_by_default_has_no_extra_task(tmp_path):
    rt = create_app(root=tmp_path, start_background=False).state.rt
    assert rt.intruder is None and len(_tasks(rt)) == 4
    assert "ml_intruder" not in rt.state.snapshot()


def test_app_shadow_wires_listener_and_task(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "room.yaml").write_text('ml_intruder: {mode: "shadow"}\n', encoding="utf-8")
    rt = create_app(root=tmp_path, start_background=False).state.rt
    assert rt.intruder is not None and len(_tasks(rt)) == 5
    assert rt.intruder.on_event in rt.bus._listeners
    rt.intruder.tick(rt.clock())
    assert rt.state.snapshot()["ml_intruder"]["level"] == "low"


def test_shadow_does_not_change_rule_alerts(tmp_path):
    """Same events through the real rules with the score off and on: identical alerts."""
    from bvl.rules import RULES  # noqa: F401  (registry loads)

    def alerts(mode):
        (tmp_path / mode).mkdir(exist_ok=True)
        cfg = tmp_path / mode / "config"
        cfg.mkdir(exist_ok=True)
        (cfg / "room.yaml").write_text(f'ml_intruder: {{mode: "{mode}"}}\n', encoding="utf-8")
        rt = create_app(root=tmp_path / mode, start_background=False).state.rt
        rt.recorder.close()
        seen = []
        rt.bus.add_listener(lambda e: seen.append(e))
        for e in (make_event("door.cross", source="sensing", title="x", zone="door",
                             data={"direction": "in", "occupancy_after": 1}, clock=rt.clock),):
            rt.bus.publish(e)
            rt.engine.handle(e)
        rt.engine.tick(rt.clock())
        if rt.intruder is not None:
            rt.intruder.tick(rt.clock())
        return sorted(e["type"] for e in seen if e["type"].startswith("alert."))

    assert alerts("off") == alerts("shadow") == ["alert.ghost"]


# ---------------------------------------------------------------------- ML5 adoption, k-of-n anomaly alarm
def test_ml_from_fragment_uses_only_adopted_models():
    frag = {"mode": "shadow", "presence": {"label": "occupied", "p": 0.9, "used": False, "adopted": False},
            "count": {"label": "2+", "p": 0.9, "used": False, "adopted": True}}
    f = ml_from_fragment(frag)
    assert f["ml_presence_p"] is None and f["ml_count"] == 2
    legacy = ml_from_fragment({"mode": "auto", "presence": {"label": "occupied", "p": 0.8, "used": True},
                               "count": {"label": "1", "p": 0.8}})
    assert legacy["ml_presence_p"] == pytest.approx(0.8) and legacy["ml_count"] is None


def test_not_adopted_ml_count_does_not_raise_excess():
    m = IntruderMonitor({})
    m.on_event({"type": "badge.swipe", "ts": 0.0, "data": {"authorized": True}})
    m.on_event({"type": "door.cross", "ts": 1.0, "data": {"direction": "in"}})
    frag = {"mode": "shadow", "count": {"label": "2+", "p": 0.95, "adopted": False}}
    for k in range(30):
        res, _ = m.tick(1.0 + k / 10, 1, zones(desk="o"), ml=frag)
    assert res["level"] == "low"


def test_anomaly_alarm_replaces_p_and_needs_nobody_badged():
    s = IntruderScorer()
    ev = IntruderEvidence(anomaly_p=1.0, anomaly_alarm=False)
    s.update(0.0, ev)
    assert s.update(3.0, ev)["evidence"]["anomaly"] == 0.0      # p alone does not count when an alarm flag is given
    r = s.update(6.0, IntruderEvidence(anomaly_p=0.2, anomaly_alarm=True))
    assert r["evidence"]["anomaly"] == 1.0
    r = s.update(9.0, IntruderEvidence(badged_inside=1, occupancy=1, anomaly_alarm=True))
    assert r["evidence"]["anomaly"] == 0.0


class _FakeFx:
    def vector(self, t):
        return [t]


class _FakeModel:
    """Windows from t >= 1.0 are odd; 3 of the last 5 -> alarm."""

    def __init__(self):
        self.scored = []

    def persistence(self):
        from bvl.sensing.ml.anomaly import Persistence

        return Persistence(3, 5)

    def score(self, x, baseline=None):
        self.scored.append(round(x[0], 3))
        return {"score": 0.0, "p": 0.99 if x[0] >= 1.0 else 0.1, "odd": x[0] >= 1.0}


def make_feed():
    from bvl.core.intruder_live import AnomalyFeed

    model = _FakeModel()
    feed = AnomalyFeed.__new__(AnomalyFeed)
    feed.__init__(model, ["0-3"])
    feed.fx = _FakeFx()
    return feed, model


def test_anomaly_feed_scores_every_stride_and_applies_k_of_n():
    feed, model = make_feed()
    alarms = {}
    for k in range(0, 8):                       # caller ticks every 0.2 s, windows are every 0.1 s
        t = 0.6 + 0.2 * k
        alarms[round(t, 1)] = feed.alarm(t)
    assert model.scored[:4] == [0.6, 0.7, 0.8, 0.9]
    assert len(model.scored) == 15               # 0.6 .. 2.0 in 0.1 s steps
    assert alarms[1.0] is False and alarms[1.2] is True    # odd windows 1.0, 1.1, 1.2 -> 3 of 5
    assert feed.p(2.0) == pytest.approx(0.99)


def test_anomaly_feed_catch_up_is_bounded():
    feed, model = make_feed()
    feed.alarm(0.0)
    feed.alarm(10.0)                             # a 10 s stall scores at most max_catchup windows
    assert len(model.scored) == 1 + feed.max_catchup and model.scored[-1] == pytest.approx(10.0)
