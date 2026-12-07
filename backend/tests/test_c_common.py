import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bvl.rules.c_common import (  # noqa: E402
    Bindings,
    Decision,
    Rule,
    presence_available,
    pretty_bytes,
    sensing_state,
)
from fakes_c import T0, FakeCtx, FakeState  # noqa: E402

HOSTS = """
soc_ip: 192.168.43.10
hosts:
  DESK-01: {ip: 192.168.43.21, zone: desk, users: [ana]}
  LAB-02: {ip: 192.168.43.22, zone: workbench, users: [carol]}
  ATTACKER: {ip: 192.168.43.23}
"""
USERS = """
users:
  ana:
    display_name: "Ana"
    host: DESK-01
    zone: desk
    password_hash: "x"
  bogdan:
    display_name: "Bogdan"
    host: null
    zone: null
    password_hash: "y"
"""


@pytest.fixture
def bindings(tmp_path):
    (tmp_path / "hosts.yaml").write_text(HOSTS, encoding="utf-8")
    (tmp_path / "portal_users.yaml").write_text(USERS, encoding="utf-8")
    return Bindings(hosts_path=tmp_path / "hosts.yaml", users_path=tmp_path / "portal_users.yaml")


def test_for_user_from_portal_users(bindings):
    assert bindings.for_user("ana") == ("DESK-01", "desk")
    assert bindings.for_user("ANA") == ("DESK-01", "desk")


def test_for_user_from_hosts_yaml(bindings):
    assert bindings.for_user("carol") == ("LAB-02", "workbench")


def test_for_user_unknown_and_unbound(bindings):
    assert bindings.for_user("zed") == (None, None)
    assert bindings.for_user("bogdan") == (None, None)


def test_missing_files(tmp_path):
    b = Bindings(hosts_path=tmp_path / "nope.yaml", users_path=tmp_path / "nope2.yaml")
    assert b.for_user("ana") == (None, None)
    assert b.zone_for_host("X") is None
    assert b.display_name("ana") == "Ana"


def test_empty_files(tmp_path):
    (tmp_path / "h.yaml").write_text("", encoding="utf-8")
    (tmp_path / "u.yaml").write_text("users:\n", encoding="utf-8")
    b = Bindings(hosts_path=tmp_path / "h.yaml", users_path=tmp_path / "u.yaml")
    assert b.for_user("ana") == (None, None)


def test_zone_for_host_and_display_name(bindings):
    assert bindings.zone_for_host("DESK-01") == "desk"
    assert bindings.zone_for_host("ATTACKER") is None
    assert bindings.display_name("ana") == "Ana"
    assert bindings.display_name("zed") == "Zed"


def test_reload(tmp_path, bindings):
    assert bindings.zone_for_host("DESK-01") == "desk"
    (tmp_path / "hosts.yaml").write_text("hosts:\n  DESK-01: {zone: rack}\n", encoding="utf-8")
    assert bindings.zone_for_host("DESK-01") == "desk"  # cached until reload
    bindings.reload()
    assert bindings.zone_for_host("DESK-01") == "rack"


def test_repo_bindings_import():
    b = Bindings()
    assert b.zone_for_host("DESK-01") == "desk"


def test_presence_available():
    assert presence_available(FakeState(sensing="blinded")) is False
    assert presence_available(FakeState(sensing="uncalibrated")) is False
    assert presence_available(FakeState(sensing="ok")) is True
    assert presence_available(FakeState(sensing="replay")) is True


def test_sensing_state_from_snapshot():
    class Snap:
        def snapshot(self):
            return {"sensing": "blinded"}

    assert sensing_state(Snap()) == "blinded"
    assert presence_available(Snap()) is False


def test_pretty_bytes():
    assert pretty_bytes(52_428_800) == "52.4 MB"
    assert pretty_bytes(500) == "0.5 KB"
    assert pretty_bytes(1_000_000) == "1.0 MB"


def test_decision_and_rule_shapes():
    d = Decision("deny", "reason")
    assert d.decision == "deny" and d.reason == "reason"
    r = Rule()
    assert r.on_auth_check({}, None, None) is None


def test_fake_state():
    st = FakeState(occupied={"desk"})
    assert st.body_in("desk") and not st.zone_empty("desk")
    assert st.zone_empty("rack")
    assert st.snapshot() == {"sensing": "ok"}


def test_fake_ctx_cooldown():
    ctx = FakeCtx()
    assert ctx.now() == T0
    assert ctx.cooldown("k", 10) is True
    assert ctx.cooldown("k", 10) is False
    ctx.t += 11
    assert ctx.cooldown("k", 10) is True


def test_fake_ctx_alert_merges_and_checks():
    ctx = FakeCtx()
    ev = ctx.alert("alert.x", severity="high", title="t", explanation="e", response="r",
                   csf=["DE.AE-03"], host="DESK-01", data={"a": 1}, related=["e_1"])
    assert ev["data"] == {"a": 1, "explanation": "e", "response": "r", "csf": ["DE.AE-03"]}
    assert ctx.alerts == [ev] and ctx.events == [ev]
    assert ev["id"] == "e_000000000001" and ev["related"] == ["e_1"]
    with pytest.raises(AssertionError):
        ctx.alert("alert.x", severity="info", title="t", explanation="e", response="r", csf=[])
    with pytest.raises(AssertionError):
        ctx.alert("alert.x", severity="high", title="x" * 81, explanation="e", response="r", csf=[])


def test_fake_ctx_command_emit_recent_config():
    ctx = FakeCtx({"bruteforce": {"cooldown_s": 5}})
    assert ctx.config("bruteforce") == {"cooldown_s": 5}
    assert ctx.config("nope") == {}
    assert ctx.command("DESK-01", "lock") == "c_1"
    assert ctx.commands == [("DESK-01", "lock", None)]
    ctx.emit("auth.verified", data={"user": "ana"})
    ctx.t += 20
    ctx.emit("auth.attempt", data={"user": "ana", "source_ip": "1.2.3.4"})
    assert len(ctx.recent("auth.", 30)) == 2
    assert len(ctx.recent("auth.", 10)) == 1
    assert len(ctx.recent("auth.attempt", 10, data__user="ana")) == 1
    assert ctx.recent("auth.attempt", 10, data__user="bob") == []


def test_fake_ctx_feed_tick_auth_check():
    calls = []

    class R(Rule):
        def on_event(self, ev, st, ctx):
            calls.append(("ev", ev["type"], ctx.now()))

        def on_tick(self, now, st, ctx):
            calls.append(("tick", now))

        def on_auth_check(self, req, st, ctx):
            return Decision("deny", req["user"])

    ctx, st = FakeCtx(), FakeState()
    ev = ctx.feed(R(), st, "auth.unlock", at=2.0, host="DESK-01", data={"user": "ana"})
    assert ev["ts"] == T0 + 2.0 and ev["host"] == "DESK-01"
    ctx.tick(R(), st, 3.0)
    assert ctx.auth_check(R(), st, {"user": "ana"}, at=4.0).reason == "ana"
    assert calls == [("ev", "auth.unlock", T0 + 2.0), ("tick", T0 + 3.0)]
