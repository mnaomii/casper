import pytest

from bvl.rules import usb_vs_body
from bvl.rules.badge_vs_body import BadgeLedger, BadgeVsBodyRule
from bvl.rules.usb_vs_body import UsbVsBodyRule
from tests.fakes_d import FakeCtx, FakeState


def _usb(body=True):
    return {"drive": "E:", "kind": "storage", "volume_label": "DEMO",
            "volume_serial_hash": "d2b7d9cb",
            "body_check": {"zone": "desk", "body": body, "sensing": "ok"}}


@pytest.fixture(autouse=True)
def hosts(tmp_path, monkeypatch):
    p = tmp_path / "hosts.yaml"
    p.write_text("hosts: {DESK-01: {zone: desk}}\n")
    monkeypatch.setattr(usb_vs_body, "HOSTS_PATH", p)


def _ctx(cfg=None):
    return FakeCtx(cfg={"usb_vs_body": cfg if cfg is not None else {"lock_on_intrusion": True}})


def _feed(ctx, st, at, host="DESK-01", zone="desk", data=None):
    return ctx.feed(UsbVsBodyRule(), st, "usb.inserted", at=at, host=host, zone=zone,
                    data=_usb() if data is None else data)


def test_badged_user_at_desk():
    ctx, st = _ctx(), FakeState()
    ctx.feed(BadgeVsBodyRule(), st, "badge.swipe", at=0,
             data={"holder": "Ana", "authorized": True, "uid_hash": "29d6b821", "known": True})
    st.occupied = {"desk"}
    _feed(ctx, st, 20)
    assert ctx.alerts == [] and ctx.commands == []
    assert len(ctx.emitted) == 1 and ctx.emitted[0]["type"] == "usb.allowed"
    assert ctx.emitted[0]["data"] == {"host": "DESK-01", "drive": "E:", "holder": "Ana"}


def test_empty_desk():
    ctx, st = _ctx(), FakeState()
    usb = _feed(ctx, st, 20)
    (a,) = ctx.alerts
    assert a["type"] == "alert.usb_intrusion" and a["severity"] == "high"
    assert a["data"]["explanation"] == ("A USB drive was plugged into DESK-01 while nobody "
                                        "with a badge was at the desk. Laptop locked.")
    assert a["data"]["response"] == "Locked DESK-01"
    assert a["data"]["csf"] == ["DE.CM-02", "DE.CM-09", "DE.AE-03"]
    assert ctx.commands == [("DESK-01", "lock")]
    assert a["related"] == [usb["id"]]


def test_unbadged_person_inside():
    ctx, st = _ctx(), FakeState(occupied={"desk"})
    st.extras["badge_ledger"] = BadgeLedger()
    st.extras["badge_ledger"].add("unknown")
    ctx.t = 1000.0
    ghost = ctx.alert("alert.ghost", severity="high", title="Ghost", explanation="x",
                      response="alert only", csf=["PR.AA-06", "DE.CM-02", "DE.AE-03"],
                      zone="door", related=[])
    usb = _feed(ctx, st, 5)
    a = ctx.alerts[-1]
    assert a["type"] == "alert.usb_intrusion" and a["data"]["unbadged_inside"] is True
    assert ctx.commands == [("DESK-01", "lock")]
    assert a["related"] == [usb["id"], ghost["id"]]


def test_cooldown():
    ctx, st = _ctx(), FakeState()
    _feed(ctx, st, 0)
    _feed(ctx, st, 10)
    assert len(ctx.alerts) == 1 and len(ctx.commands) == 1
    _feed(ctx, st, 31)
    assert len(ctx.alerts) == 2


def test_lock_disabled():
    ctx, st = _ctx({"lock_on_intrusion": False}), FakeState()
    _feed(ctx, st, 0)
    (a,) = ctx.alerts
    assert a["data"]["explanation"] == ("A USB drive was plugged into DESK-01 while nobody "
                                        "with a badge was at the desk.")
    assert a["data"]["response"] == "alert only"
    assert ctx.commands == []


def test_missing_ledger():
    ctx, st = _ctx(), FakeState(occupied={"desk"})
    st.extras = {}
    _feed(ctx, st, 0)
    assert ctx.alerts == [] and [e["type"] for e in ctx.emitted] == ["usb.allowed"]
    assert ctx.emitted[0]["data"]["holder"] == "unknown"


def test_zone_resolution():
    ctx, st = _ctx(), FakeState()
    data = {"drive": "E:", "volume_serial_hash": "x"}
    _feed(ctx, st, 0, zone=None, data=data)
    assert ctx.alerts[-1]["zone"] == "desk"
    _feed(ctx, st, 100, host="NOPE", zone=None, data=data)
    assert ctx.alerts[-1]["zone"] == "desk"


def test_another_host_not_in_cooldown():
    ctx, st = _ctx(), FakeState()
    _feed(ctx, st, 0)
    _feed(ctx, st, 5, host="DESK-02")
    assert len(ctx.alerts) == 2
    assert ctx.commands == [("DESK-01", "lock"), ("DESK-02", "lock")]
