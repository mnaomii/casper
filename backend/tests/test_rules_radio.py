import pytest

from bvl.rules import radio
from bvl.rules.radio import CSF_TAGS, RadioRule
from tests.fakes_d import FakeCtx, FakeState

BURST = {"count": 30, "window_s": 5, "node": 1, "bssid_hash": "2d15081b",
         "target_hash": "broadcast", "reasons": [7]}
ROGUE = {"ssid": "BVL-Corp", "bssid_hash": "a1b2c3d4", "channel": 6,
         "security": "WPA2-Personal", "expected_bssids": ["2d15081b"],
         "reason": "unknown_bssid"}
DEAUTH_MSG = ("Deauthentication flood detected on channel 11: "
              "someone may be trying to knock devices off Wi-Fi.")


@pytest.fixture
def room(monkeypatch, tmp_path):
    p = tmp_path / "room.yaml"
    p.write_text("sensing:\n  channel: 11\n", encoding="utf-8")
    monkeypatch.setattr(radio, "ROOM_YAML", p)


def test_deauth_flood_alert(room):
    ctx, rule, st = FakeCtx(), RadioRule(), FakeState()
    ev = ctx.feed(rule, st, "radio.deauth_burst", at=0, data=BURST)
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.deauth_flood" and a["severity"] == "high"
    assert a["data"]["explanation"] == DEAUTH_MSG
    assert a["data"]["csf"] == ["DE.CM-01", "DE.AE-02"] == CSF_TAGS["alert.deauth_flood"]
    assert a["data"]["response"] == "alert only"
    assert a["related"] == [ev["id"]] and a["zone"] is None
    assert a["data"]["count"] == 30 and a["data"]["bssid_hash"] == "2d15081b"


def test_deauth_cooldown(room):
    ctx, rule, st = FakeCtx(), RadioRule(), FakeState()
    ctx.feed(rule, st, "radio.deauth_burst", at=0, data=BURST)
    ctx.feed(rule, st, "radio.deauth_burst", at=10, data=BURST)
    assert len(ctx.alerts) == 1
    ctx.feed(rule, st, "radio.deauth_burst", at=31, data=BURST)
    assert len(ctx.alerts) == 2
    ctx.feed(rule, st, "radio.deauth_burst", at=32, data={**BURST, "bssid_hash": "ffffffff"})
    assert len(ctx.alerts) == 3


def test_missing_room_yaml(monkeypatch, tmp_path):
    monkeypatch.setattr(radio, "ROOM_YAML", tmp_path / "nope.yaml")
    assert radio._sensing_channel() is None
    ctx = FakeCtx()
    ctx.feed(RadioRule(), FakeState(), "radio.deauth_burst", at=0, data=BURST)
    assert ctx.alerts[0]["data"]["explanation"] == (
        "Deauthentication flood detected on the sensing channel: "
        "someone may be trying to knock devices off Wi-Fi.")


def test_rogue_unknown_bssid(room):
    ctx = FakeCtx()
    ev = ctx.feed(RadioRule(), FakeState(), "radio.rogue_ap", at=0, data=ROGUE)
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.rogue_ap" and a["severity"] == "high"
    assert a["data"]["explanation"] == (
        "A network named BVL-Corp appeared from an unknown device (a1b2c3d4); "
        "it may be an evil twin of our Wi-Fi.")
    assert a["data"]["csf"] == ["DE.CM-01", "DE.AE-02"]
    assert a["related"] == [ev["id"]] and a["data"]["ssid"] == "BVL-Corp"


def test_rogue_missing_reason_is_unknown_bssid(room):
    data = {k: v for k, v in ROGUE.items() if k != "reason"}
    ctx = FakeCtx()
    ctx.feed(RadioRule(), FakeState(), "radio.rogue_ap", at=0, data=data)
    assert "from an unknown device (a1b2c3d4)" in ctx.alerts[0]["data"]["explanation"]


def test_rogue_weaker_security_and_cooldown(room):
    ctx, rule, st = FakeCtx(), RadioRule(), FakeState()
    data = {**ROGUE, "reason": "weaker_security", "security": "Open"}
    ctx.feed(rule, st, "radio.rogue_ap", at=0, data=data)
    assert ctx.alerts[0]["data"]["explanation"] == (
        "A network named BVL-Corp appeared with weaker security (Open) than our own; "
        "it may be an evil twin.")
    ctx.feed(rule, st, "radio.rogue_ap", at=5, data=data)
    assert len(ctx.alerts) == 1


def test_no_inline_csf():
    src = open(radio.__file__, encoding="utf-8").read()
    assert "csf=[" not in src
