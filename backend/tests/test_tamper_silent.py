from fakes_a import FakeCtx, FakeState, make_snapshot

from bvl.rules.tamper import TamperRule

NOW = 100.0


def tick(rule, st, ctx, now):
    ctx.t = now
    rule.on_tick(now, st, ctx)


def setup(**snap_kw):
    st = FakeState(make_snapshot(NOW, **snap_kw))
    ctx = FakeCtx(config={"tamper": {"silent_s": 2.0}})
    return TamperRule(), st, ctx


def test_a_all_fresh():
    rule, st, ctx = setup()
    tick(rule, st, ctx, NOW)
    assert ctx.events == []
    assert not st.extras.get("blinded")


def test_b_one_offline():
    rule, st, ctx = setup(last_seen={2: NOW - 3.0})
    tick(rule, st, ctx, NOW)
    assert len(ctx.events) == 1
    ev = ctx.events[0]
    assert ev["type"] == "alert.node_offline"
    assert ev["severity"] == "medium"
    assert ev["data"]["node"] == 2
    assert ev["csf"] == ["DE.CM-02", "PR.IR"]
    assert ev["response"] == "alert only"
    assert not ctx.of("alert.sensing_blinded")


def test_c_two_offline_blinded():
    rule, st, ctx = setup(last_seen={1: NOW - 3.0, 2: NOW - 3.0})
    tick(rule, st, ctx, NOW)
    assert len(ctx.of("alert.node_offline")) == 2
    blinded = ctx.of("alert.sensing_blinded")
    assert len(blinded) == 1
    b = blinded[0]
    assert b["severity"] == "high"
    assert b["data"]["reason"] == "silent"
    assert b["data"]["nodes"] == [1, 2]
    assert len(b["related"]) == 2
    assert st.extras["blinded"] is True


def test_d_armed_one_silent():
    rule, st, ctx = setup(last_seen={3: NOW - 3.0}, armed=True)
    tick(rule, st, ctx, NOW)
    assert len(ctx.of("alert.node_offline")) == 1
    assert len(ctx.of("alert.sensing_blinded")) == 1


def test_e_cooldown():
    rule, st, ctx = setup(last_seen={1: NOW - 3.0, 2: NOW - 3.0})
    tick(rule, st, ctx, NOW)
    n = len(ctx.events)
    for later in (NOW + 1, NOW + 31):          # nodes 0 and 3 keep talking
        for n_ok in ("0", "3"):
            st.snap["nodes"][n_ok]["last_seen"] = later - 0.2
        if later == NOW + 1:
            tick(rule, st, ctx, later)
            assert len(ctx.events) == n
    tick(rule, st, ctx, NOW + 31)
    assert len(ctx.of("alert.node_offline")) == 4
    assert len(ctx.of("alert.sensing_blinded")) == 2


def test_f_never_seen():
    rule, st, ctx = setup(last_seen={3: None})
    tick(rule, st, ctx, NOW)
    assert ctx.events == []


def test_g_sim_mode():
    rule, st, ctx = setup(last_seen={1: NOW - 3.0, 2: NOW - 3.0}, mode="sim")
    tick(rule, st, ctx, NOW)
    assert ctx.events == []
