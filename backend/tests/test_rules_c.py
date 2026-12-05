"""Role C rule tests (C3.1 LoginVsBodyRule; C3.2/C3.3 append their own sections)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bvl.rules.c_common import Bindings  # noqa: E402
from fakes_c import FakeCtx, FakeState  # noqa: E402

HOSTS = """
hosts:
  DESK-01: {ip: 192.168.43.21, zone: desk, users: [ana]}
  ATTACKER: {ip: 192.168.43.23}
"""
USERS = """
users:
  ana: {display_name: "Ana", host: DESK-01, zone: desk, password_hash: "x"}
  bogdan: {display_name: "Bogdan", host: null, zone: null, password_hash: "y"}
"""
ATTACKER_IP = "192.168.43.23"


@pytest.fixture
def bindings(tmp_path):
    (tmp_path / "hosts.yaml").write_text(HOSTS, encoding="utf-8")
    (tmp_path / "portal_users.yaml").write_text(USERS, encoding="utf-8")
    return Bindings(hosts_path=tmp_path / "hosts.yaml", users_path=tmp_path / "portal_users.yaml")


# --- LoginVsBodyRule ---
from bvl.rules.login_vs_body import LoginVsBodyRule  # noqa: E402

LOGIN_CSF = ["PR.AA-03", "DE.CM-03", "DE.AE-03"]


def login_req(user="ana", ip=ATTACKER_IP, **extra):
    return {"user": user, "source_ip": ip, "kind": "web", **extra}


def test_login_empty_desk_denied_and_locked(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    attempt = ctx.feed(rule, st, "auth.attempt", data={"user": "ana", "source_ip": ATTACKER_IP, "password_ok": True})
    d = ctx.auth_check(rule, st, login_req())
    assert d.decision == "deny" and d.reason == "No one is physically at DESK-01"
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.login_no_body" and a["severity"] == "high"
    assert a["data"]["csf"] == LOGIN_CSF
    assert a["data"]["response"] == "login denied, DESK-01 locked"
    assert a["data"]["explanation"] == ("Ana's password was used from 192.168.43.23 while nobody was at the desk. "
                                        "Treating it as stolen credentials: login denied, DESK-01 locked.")
    assert a["related"] == [attempt["id"]]
    assert a["host"] == "DESK-01" and a["zone"] == "desk"
    assert ctx.commands == [("DESK-01", "lock", None)]


def test_login_body_present_verified(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState(occupied={"desk"})
    assert ctx.auth_check(rule, st, login_req()) is None
    assert [e["type"] for e in ctx.emitted] == ["auth.verified"]
    assert ctx.emitted[0]["data"] == {"user": "ana", "host": "DESK-01", "zone": "desk"}
    assert ctx.emitted[0]["title"] == "Login verified by physical presence"
    assert ctx.alerts == [] and ctx.commands == []


def test_login_lock_off(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx({"login_vs_body": {"lock_on_deny": False}}), FakeState()
    d = ctx.auth_check(rule, st, login_req())
    assert d.decision == "deny"
    assert len(ctx.alerts) == 1 and ctx.commands == []
    assert "locked" not in ctx.alerts[0]["data"]["explanation"]
    assert ctx.alerts[0]["data"]["response"] == "login denied"


@pytest.mark.parametrize("sensing", ["blinded", "uncalibrated"])
def test_login_degraded_sensing(bindings, sensing):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState(sensing=sensing)
    assert ctx.auth_check(rule, st, login_req()) is None
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["severity"] == "medium" and a["data"]["degraded"] is True and a["data"]["sensing"] == sensing
    assert ctx.commands == []


def test_login_cooldown(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    assert ctx.auth_check(rule, st, login_req(), at=0).decision == "deny"
    assert ctx.auth_check(rule, st, login_req(), at=5).decision == "deny"
    assert len(ctx.alerts) == 1 and len(ctx.commands) == 1
    assert ctx.auth_check(rule, st, login_req(), at=31).decision == "deny"
    assert len(ctx.alerts) == 2


def test_login_unbound_user_no_opinion(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    assert ctx.auth_check(rule, st, login_req("bogdan")) is None
    assert ctx.events == [] and ctx.commands == []


def test_login_host_hint_binding(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    d = ctx.auth_check(rule, st, login_req("zed", host_hint="DESK-01"))
    assert d.decision == "deny"
    assert ctx.commands == [("DESK-01", "lock", None)]


def test_login_unlock_empty_desk(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    ev = ctx.feed(rule, st, "auth.unlock", at=0, host="DESK-01", data={"user": "ana"})
    ctx.tick(rule, st, 1.0)
    assert ctx.alerts == []
    ctx.tick(rule, st, 2.5)
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.unlock_no_body" and a["severity"] == "high" and a["related"] == [ev["id"]]
    assert a["data"]["csf"] == LOGIN_CSF and a["data"]["response"] == "DESK-01 locked"
    assert ctx.commands == [("DESK-01", "lock", None)]
    ctx.tick(rule, st, 3.0)
    assert len(ctx.alerts) == 1


def test_login_unlock_body_arrives_in_grace(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    ctx.feed(rule, st, "auth.unlock", at=0, host="DESK-01", data={"user": "ana"})
    st.occupied.add("desk")
    ctx.tick(rule, st, 1.0)
    ctx.tick(rule, st, 2.5)
    assert ctx.alerts == [] and ctx.commands == []


def test_login_unlock_with_body(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState(occupied={"desk"})
    ctx.feed(rule, st, "auth.unlock", at=0, host="DESK-01", data={"user": "ana"})
    ctx.tick(rule, st, 3.0)
    assert ctx.alerts == [] and ctx.commands == []


def test_login_unlock_unbound_host(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    ctx.feed(rule, st, "auth.unlock", at=0, host="ATTACKER", data={"user": "x"})
    ctx.tick(rule, st, 3.0)
    assert ctx.alerts == [] and ctx.commands == []


def test_login_unlock_sensing_unavailable_no_alert(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState(sensing="blinded")
    ctx.feed(rule, st, "auth.unlock", at=0, host="DESK-01", data={"user": "ana"})
    ctx.tick(rule, st, 3.0)
    assert ctx.alerts == []


def test_login_alerts_pass_fake_ctx_checks(bindings):
    # FakeCtx.alert asserts severity and title length; a long username must still fit 80 chars
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    user = "u" * 70
    d = ctx.auth_check(rule, st, login_req(user, host_hint="DESK-01"))
    assert d.decision == "deny"
    assert all(len(a["title"]) <= 80 for a in ctx.alerts)


def test_login_rule_is_registered():
    import bvl.rules as rules
    assert ("login_vs_body", "LoginVsBodyRule") in rules._RULE_TABLE
    assert "login_vs_body" not in rules.LOAD_ERRORS
