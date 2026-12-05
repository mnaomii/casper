from fakes_a import FakeCtx, FakeState, make_snapshot

from bvl.rules.tamper import TamperRule

T0 = 100.0
NODE2 = ["1-2", "2-3", "0-2"]


def setup(**snap_kw):
    st = FakeState(make_snapshot(T0, **snap_kw))
    ctx = FakeCtx(config={"tamper": {"silent_s": 2.0, "rate_drop_ratio": 0.2, "rssi_drop_db": 15}})
    return TamperRule(), st, ctx


def set_links(st, lids, rate=50.0, rssi=-45.0):
    for lid in lids:
        st.snap["links"][lid]["rate_hz"] = rate
        st.snap["links"][lid]["rssi"] = rssi


def run(rule, st, ctx, start, end):
    """Tick every 0.1 s from start to end inclusive; nodes keep sending (fresh last_seen)."""
    for i in range(round((end - start) * 10) + 1):
        t = round(start + i * 0.1, 1)
        for node in st.snap["nodes"].values():
            node["last_seen"] = t - 0.2
        ctx.t = t
        rule.on_tick(t, st, ctx)


def shielded(ctx):
    return [e for e in ctx.of("alert.sensing_blinded") if e["data"].get("reason") == "shielded"]


def shield_node2(rule, st, ctx):
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, T0, 102.0)


def test_a_rate_collapse():
    rule, st, ctx = setup()
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, T0, 101.9)
    assert shielded(ctx) == []
    run(rule, st, ctx, 102.0, 102.0)
    alerts = shielded(ctx)
    assert len(alerts) == 1
    a = alerts[0]
    assert a["data"]["node"] == 2
    assert sorted(a["data"]["links"]) == sorted(NODE2)
    assert a["severity"] == "high"
    assert a["csf"] == ["DE.CM-02", "PR.IR"]
    assert st.extras["blinded"] is True
    run(rule, st, ctx, 102.1, 105.0)
    assert len(shielded(ctx)) == 1


def test_b_rssi_drop():
    rule, st, ctx = setup()
    set_links(st, NODE2, rssi=-62.0)
    run(rule, st, ctx, T0, 102.0)
    assert len(shielded(ctx)) == 1

    rule, st, ctx = setup()
    set_links(st, NODE2, rssi=-55.0)
    run(rule, st, ctx, T0, 103.0)
    assert shielded(ctx) == []


def test_c_two_of_three():
    rule, st, ctx = setup()
    set_links(st, NODE2[:2], rate=5.0)
    run(rule, st, ctx, T0, 104.0)
    assert ctx.events == []


def test_d_short_drop_resets_timer():
    rule, st, ctx = setup()
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, T0, 101.5)
    set_links(st, NODE2)
    run(rule, st, ctx, 101.6, 101.6)
    assert rule._bad_since == {}
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, 101.7, 103.6)      # 1.9 s since the restart
    assert shielded(ctx) == []
    run(rule, st, ctx, 103.7, 103.7)
    assert len(shielded(ctx)) == 1


def test_e_restore():
    rule, st, ctx = setup()
    shield_node2(rule, st, ctx)
    run(rule, st, ctx, 102.1, 109.9)
    set_links(st, NODE2)
    run(rule, st, ctx, 110.0, 114.9)
    assert ctx.of("system.sensing_restored") == []
    run(rule, st, ctx, 115.0, 115.0)
    restored = ctx.of("system.sensing_restored")
    assert len(restored) == 1
    r = restored[0]
    assert r["data"] == {"nodes": [2], "suggestion": "recalibrate_empty"}
    assert r["severity"] == "info"
    assert r["layer"] == "system"
    assert st.extras["blinded"] is False
    run(rule, st, ctx, 115.1, 125.0)
    assert len(ctx.of("system.sensing_restored")) == 1


def test_f_restore_timer_restarts():
    rule, st, ctx = setup()
    shield_node2(rule, st, ctx)
    run(rule, st, ctx, 102.1, 109.9)
    set_links(st, NODE2)
    run(rule, st, ctx, 110.0, 111.9)
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, 112.0, 112.0)
    set_links(st, NODE2)
    run(rule, st, ctx, 112.1, 117.0)       # good again from 112.1 -> restore at 117.1
    assert ctx.of("system.sensing_restored") == []
    run(rule, st, ctx, 117.1, 117.1)
    assert len(ctx.of("system.sensing_restored")) == 1
    assert len(shielded(ctx)) == 1        # the 0.1 s relapse did not re-alert


def test_g_silent_then_restored():
    rule, st, ctx = setup(last_seen={1: T0 - 3.0, 2: T0 - 3.0})
    ctx.t = T0
    rule.on_tick(T0, st, ctx)
    assert st.extras["blinded"] is True
    run(rule, st, ctx, 101.0, 105.9)       # all nodes fresh from 101.0
    assert ctx.of("system.sensing_restored") == []
    run(rule, st, ctx, 106.0, 106.0)
    restored = ctx.of("system.sensing_restored")
    assert len(restored) == 1
    assert restored[0]["data"]["nodes"] == [1, 2]
    assert st.extras["blinded"] is False


def test_h_uncalibrated():
    rule, st, ctx = setup(sensing="uncalibrated")
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, T0, 104.0)
    assert ctx.events == []


def test_h2_empty_baseline():
    rule, st, ctx = setup()
    st.snap["calibration"]["baseline"] = {}
    set_links(st, NODE2, rate=5.0)
    run(rule, st, ctx, T0, 104.0)
    assert ctx.events == []
