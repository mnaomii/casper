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


# --- BruteforceRule ---
from bvl.rules.bruteforce import BruteforceRule  # noqa: E402

BF_IP = "192.168.43.23"


def _fail(ctx, rule, at, ip=BF_IP, user="ana", ok=False):
    return ctx.feed(rule, FakeState(), "auth.attempt", at=at,
                    data={"user": user, "source_ip": ip, "password_ok": ok, "kind": "web"})


def test_bruteforce_fifth_failure_alerts():
    rule, ctx = BruteforceRule(), FakeCtx()
    for t in range(4):
        _fail(ctx, rule, t)
    assert ctx.alerts == []
    _fail(ctx, rule, 4)
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.bruteforce" and a["severity"] == "high"
    assert a["data"]["csf"] == ["PR.AA-03", "DE.CM-01", "DE.AE-02"]
    assert a["data"]["explanation"] == ("5 wrong passwords for ana from 192.168.43.23 within 60 s. "
                                        "Looks like an automated guessing attack: source blocked for 5 min.")
    assert a["data"]["response"] == "source IP blocked for 5 min"
    assert a["title"] == "Brute force from 192.168.43.23 against ana"
    assert a["host"] is None
    assert len(a["related"]) == 5
    assert a["data"]["source_ip"] == BF_IP and a["data"]["failures"] == 5


def test_bruteforce_correct_passwords_never_count():
    rule, ctx = BruteforceRule(), FakeCtx()
    for t in range(10):
        _fail(ctx, rule, t, ok=True)
    assert ctx.alerts == []
    assert ctx.auth_check(rule, FakeState(), {"source_ip": BF_IP}) is None


def test_bruteforce_missing_password_ok_ignored():
    rule, ctx = BruteforceRule(), FakeCtx()
    for t in range(6):
        ctx.feed(rule, FakeState(), "auth.attempt", at=t, data={"user": "ana", "source_ip": BF_IP})
    assert ctx.alerts == []


def test_bruteforce_window_slides():
    rule, ctx = BruteforceRule(), FakeCtx()
    for t in (0, 20, 40, 70, 90, 110):
        _fail(ctx, rule, t)
    assert ctx.alerts == []


def test_bruteforce_auth_check_denies_blocked_ip():
    rule, ctx, st = BruteforceRule(), FakeCtx(), FakeState()
    for t in range(5):
        _fail(ctx, rule, t)
    dec = ctx.auth_check(rule, st, {"user": "ana", "source_ip": BF_IP}, at=10)
    assert dec is not None and dec.decision == "deny" and BF_IP in dec.reason
    assert ctx.auth_check(rule, st, {"user": "ana", "source_ip": "192.168.43.99"}, at=10) is None
    assert ctx.auth_check(rule, st, {"user": "ana", "source_ip": BF_IP}, at=4 + 301) is None
    assert BF_IP not in rule._blocked


def test_bruteforce_cooldown_one_alert():
    rule, ctx = BruteforceRule(), FakeCtx()
    for i in range(7):
        _fail(ctx, rule, i * 1.4)
    assert len(ctx.alerts) == 1


def test_bruteforce_ips_counted_separately():
    rule, ctx = BruteforceRule(), FakeCtx()
    for t in range(4):
        _fail(ctx, rule, t, ip="192.168.43.23")
        _fail(ctx, rule, t + 0.5, ip="192.168.43.24")
    assert ctx.alerts == []
    _fail(ctx, rule, 5, ip="192.168.43.24")
    assert len(ctx.alerts) == 1 and ctx.alerts[0]["data"]["source_ip"] == "192.168.43.24"


@pytest.mark.parametrize("ip", ["", None, "local"])
def test_bruteforce_empty_or_local_ip_ignored(ip):
    rule, ctx = BruteforceRule(), FakeCtx()
    for t in range(6):
        _fail(ctx, rule, t, ip=ip)
    assert ctx.alerts == [] and rule._fails == {}


def test_bruteforce_custom_config():
    rule = BruteforceRule()
    ctx = FakeCtx({"bruteforce": {"max_failures": 3, "window_s": 10, "block_s": 120}})
    for t in range(3):
        _fail(ctx, rule, t)
    assert len(ctx.alerts) == 1
    assert "source blocked for 2 min" in ctx.alerts[0]["data"]["explanation"]
    assert "within 10 s" in ctx.alerts[0]["data"]["explanation"]


def test_bruteforce_odd_block_seconds_text():
    rule = BruteforceRule()
    ctx = FakeCtx({"bruteforce": {"max_failures": 2, "window_s": 10, "block_s": 90}})
    for t in range(2):
        _fail(ctx, rule, t)
    assert ctx.alerts[0]["data"]["explanation"].endswith("source blocked for 90 s.")


def test_bruteforce_old_failures_pruned():
    rule, ctx = BruteforceRule(), FakeCtx()
    _fail(ctx, rule, 0, ip="192.168.43.50")
    _fail(ctx, rule, 100, ip="192.168.43.51")
    assert "192.168.43.50" not in rule._fails


# --- ExfilRule ---
from bvl.rules.exfil import ExfilRule  # noqa: E402

SPIKE = {"pid": 4242, "process": "python.exe", "exe": "C:\\Python\\python.exe", "remote_ip": "192.168.43.23",
         "remote_port": 9000, "rate_bps": 8000000, "bytes_total": 52428800, "allowlisted": False}
EXFIL_CSF = ["PR.DS-02", "DE.CM-01", "DE.CM-09", "DE.AE-03", "DE.AE-08"]


class _Ledger:
    def __init__(self, unbadged):
        self.unbadged = unbadged

    def has_unbadged_inside(self):
        return self.unbadged


def _spike(ctx, rule, st, at=0, host="DESK-01", **over):
    return ctx.feed(rule, st, "net.upload_spike", at=at, host=host, data={**SPIKE, **over})


def test_exfil_empty_desk_remote_malware(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState())
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.exfiltration" and a["severity"] == "critical"
    assert a["data"]["classification"] == "remote_malware"
    assert ctx.commands == [("DESK-01", "suspend", {"pid": 4242}), ("DESK-01", "isolate", None)]
    assert a["data"]["explanation"] == (
        "A program (python.exe, pid 4242) on DESK-01 uploaded 52.4 MB to 192.168.43.23:9000, which is not on the "
        "allowlist, while nobody was at the desk. Classified as remote attacker or malware: process suspended, "
        "DESK-01 isolated.")
    assert a["data"]["response"] == "process suspended, host isolated"
    assert a["zone"] == "desk" and a["host"] == "DESK-01"
    assert a["data"]["bytes_total"] == 52428800 and a["data"]["remote_port"] == 9000


def test_exfil_alert_before_commands(bindings):
    """Timeline order (C3.5): alert.exfiltration, then suspend, then isolate."""
    rule, ctx = ExfilRule(bindings), FakeCtx()
    order = []
    alert, command = ctx.alert, ctx.command
    ctx.alert = lambda type, **kw: (order.append(type), alert(type, **kw))[1]
    ctx.command = lambda host, cmd, *a, **kw: (order.append(cmd), command(host, cmd, *a, **kw))[1]
    _spike(ctx, rule, FakeState())
    assert order == ["alert.exfiltration", "suspend", "isolate"]


def test_exfil_allowlisted_ignored(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(), allowlisted=True)
    assert ctx.alerts == [] and ctx.commands == []


def test_exfil_insider(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(occupied={"desk"}, extras={"badge_ledger": _Ledger(False)}))
    a = ctx.alerts[0]
    assert a["severity"] == "high" and a["data"]["classification"] == "insider"
    assert "while a badged person was at the desk. Classified as insider or user action" in a["data"]["explanation"]
    assert ctx.commands == [("DESK-01", "suspend", {"pid": 4242}), ("DESK-01", "isolate", None)]


def test_exfil_physical_intruder(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(occupied={"desk"}, extras={"badge_ledger": _Ledger(True)}))
    a = ctx.alerts[0]
    assert a["severity"] == "critical" and a["data"]["classification"] == "physical_intruder"
    assert a["data"]["explanation"].endswith("go to the room now.")
    assert len(ctx.commands) == 2


def test_exfil_body_without_ledger_is_insider(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(occupied={"desk"}))
    assert ctx.alerts[0]["data"]["classification"] == "insider"


def test_exfil_cooldown_per_host(bindings):
    rule, ctx, st = ExfilRule(bindings), FakeCtx(), FakeState()
    _spike(ctx, rule, st, at=0)
    _spike(ctx, rule, st, at=30, pid=5555)
    assert len(ctx.alerts) == 1 and len(ctx.commands) == 2
    _spike(ctx, rule, st, at=61, pid=5555)
    assert len(ctx.alerts) == 2
    assert ctx.commands[-2:] == [("DESK-01", "suspend", {"pid": 5555}), ("DESK-01", "isolate", None)]


def test_exfil_csf_and_related(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    ev = _spike(ctx, rule, FakeState())
    a = ctx.alerts[0]
    assert a["data"]["csf"] == EXFIL_CSF
    assert a["related"] == [ev["id"]]


def test_exfil_unbound_host_is_remote(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(occupied={"desk"}), host="LAPTOP-99")
    a = ctx.alerts[0]
    assert a["data"]["classification"] == "remote_malware" and a["zone"] is None
    assert ctx.commands[0] == ("LAPTOP-99", "suspend", {"pid": 4242})


def test_exfil_title_capped(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(), process="p" * 36 + ".exe")
    assert len(ctx.alerts[0]["title"]) <= 80


def test_exfil_missing_pid_still_isolates(bindings):
    rule, ctx = ExfilRule(bindings), FakeCtx()
    _spike(ctx, rule, FakeState(), pid=None)
    assert ctx.commands == [("DESK-01", "isolate", None)]
    assert len(ctx.alerts) == 1


def test_exfil_custom_cooldown(bindings):
    rule, ctx, st = ExfilRule(bindings), FakeCtx({"exfil": {"cooldown_s": 10}}), FakeState()
    _spike(ctx, rule, st, at=0)
    _spike(ctx, rule, st, at=11)
    assert len(ctx.alerts) == 2


# --- LoginVsBodyRule: windows logons ---
def _winlogon(ctx, rule, st, *, ok=True, logon_type=10, kind="windows", at=0, user="ana"):
    return ctx.feed(rule, st, "auth.attempt", at=at, host="DESK-01",
                    data={"user": user, "source_ip": None, "kind": kind, "password_ok": ok,
                          "event_id": 4624 if ok else 4625, "logon_type": logon_type})


def test_winlogon_rdp_empty_desk_alert_and_lock(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    ev = _winlogon(ctx, rule, st)
    ctx.tick(rule, st, 1.0)
    assert ctx.alerts == []
    ctx.tick(rule, st, 2.5)
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.login_no_body" and a["severity"] == "high"
    assert a["title"] == "Windows logon for ana on DESK-01 with nobody at the desk"
    assert a["data"]["explanation"] == ("Ana logged on to DESK-01 through Windows remote desktop while nobody was "
                                        "at the desk. Treating it as stolen credentials: DESK-01 locked.")
    assert a["data"]["response"] == "DESK-01 locked" and a["data"]["csf"] == LOGIN_CSF
    assert a["data"]["kind"] == "windows" and a["data"]["logon_type"] == 10
    assert a["related"] == [ev["id"]]
    assert ctx.commands == [("DESK-01", "lock", None)]
    ctx.tick(rule, st, 3.0)
    assert len(ctx.alerts) == 1


def test_winlogon_with_body_nothing(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState(occupied={"desk"})
    _winlogon(ctx, rule, st)
    ctx.tick(rule, st, 2.5)
    assert ctx.alerts == [] and ctx.commands == []


def test_winlogon_failed_ignored(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    _winlogon(ctx, rule, st, ok=False)
    ctx.tick(rule, st, 2.5)
    assert ctx.alerts == [] and ctx.commands == []


def test_winlogon_sensing_blinded_nothing(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState(sensing="blinded")
    _winlogon(ctx, rule, st)
    ctx.tick(rule, st, 2.5)
    assert ctx.alerts == [] and ctx.commands == []


def test_winlogon_web_kind_ignored(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    _winlogon(ctx, rule, st, kind="web")
    ctx.tick(rule, st, 2.5)
    assert ctx.alerts == [] and ctx.commands == []


def test_winlogon_local_no_rdp_wording_and_lock_off(bindings):
    rule = LoginVsBodyRule(bindings)
    ctx, st = FakeCtx({"login_vs_body": {"lock_on_deny": False}}), FakeState()
    _winlogon(ctx, rule, st, logon_type=2)
    ctx.tick(rule, st, 2.5)
    a = ctx.alerts[0]
    assert a["data"]["explanation"] == ("Ana logged on to DESK-01 through Windows while nobody was at the desk. "
                                        "Treating it as stolen credentials.")
    assert a["data"]["response"] == "alert only" and ctx.commands == []


def test_winlogon_body_arrives_in_grace(bindings):
    rule, ctx, st = LoginVsBodyRule(bindings), FakeCtx(), FakeState()
    _winlogon(ctx, rule, st)
    st.occupied.add("desk")
    ctx.tick(rule, st, 2.5)
    assert ctx.alerts == []
