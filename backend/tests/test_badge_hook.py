"""Tests for the badge hook, loader and alert.badge_denied (card D2.2)."""

import json
import shutil
import types
from pathlib import Path

import pytest

import bvl.rules.badge_vs_body as bvb
from bvl.ingest.parser import BadgeRecord
from bvl.rules.badge_vs_body import BadgeVsBodyRule, handle_badge_record, load_badges
from fakes_d import FakeCtx, FakeState

REPO_ROOT = Path(__file__).resolve().parents[2]
UNKNOWN = {"uid_hash": "e0c9e1f8", "holder": "unknown", "authorized": False, "known": False}


@pytest.fixture
def badges(monkeypatch, tmp_path):
    monkeypatch.setenv("BVL_SALT", "testsalt")
    p = tmp_path / "badges.yaml"
    shutil.copy(REPO_ROOT / "config" / "badges.yaml", p)
    monkeypatch.setattr(bvb, "BADGES_PATH", p)
    return p


def _run(uid):
    events = []
    handle_badge_record(types.SimpleNamespace(node=0, ts_us=1, uid=uid), events.append)
    return events


def test_known_authorized(badges):
    events = _run("04A1B2C3")
    assert len(events) == 1
    assert events[0]["type"] == "badge.swipe"
    assert events[0]["data"] == {"uid_hash": "29d6b821", "holder": "Ana", "authorized": True, "known": True}


def test_colon_lowercase_same_hash(badges):
    assert _run("04:a1:b2:c3")[0]["data"]["uid_hash"] == "29d6b821"


def test_unknown_uid(badges):
    assert _run("0A1B2C3D")[0]["data"] == UNKNOWN


def test_no_raw_uid_emitted(badges):
    for uid in ("04A1B2C3", "0A1B2C3D"):
        for e in _run(uid):
            dumped = json.dumps(e)
            assert "04A1B2C3" not in dumped and "0A1B2C3D" not in dumped


def test_known_unauthorized(badges):
    badges.write_text(badges.read_text() + '  - uid: "0A1B2C3D"\n    holder: "Eve"\n'
                      '    authorized: false\n    zones: []\n')
    data = _run("0A1B2C3D")[0]["data"]
    assert data["known"] is True and data["authorized"] is False and data["holder"] == "Eve"


def test_real_badge_record_uid_hex_alias(badges):
    events = []
    handle_badge_record(BadgeRecord(node=0, ts_us=1, uid_hex="04A1B2C3"), events.append)
    assert events[0]["data"]["uid_hash"] == "29d6b821"


def test_rule_denied_and_cooldown():
    rule, st, ctx = BadgeVsBodyRule(), FakeState(), FakeCtx()
    ev = ctx.feed(rule, st, "badge.swipe", at=0, data=UNKNOWN)
    assert len(ctx.alerts) == 1
    a = ctx.alerts[0]
    assert a["type"] == "alert.badge_denied" and a["severity"] == "medium"
    assert a["data"]["csf"] == ["PR.AA-06", "DE.CM-02"]
    assert a["related"] == [ev["id"]]
    assert a["data"]["explanation"] == "An unknown badge (id e0c9e1f8) was presented at the door."
    ctx.feed(rule, st, "badge.swipe", at=5, data=UNKNOWN)
    assert len(ctx.alerts) == 1
    ctx.feed(rule, st, "badge.swipe", at=11.5, data=UNKNOWN)
    assert len(ctx.alerts) == 2


def test_rule_known_unauthorized_explanation():
    rule, st, ctx = BadgeVsBodyRule(), FakeState(), FakeCtx()
    ctx.feed(rule, st, "badge.swipe", at=0,
             data={"uid_hash": "aa", "holder": "Eve", "authorized": False, "known": True})
    assert ctx.alerts[0]["data"]["explanation"] == "The badge of Eve is not authorized."


def test_rule_authorized_no_alert():
    rule, st, ctx = BadgeVsBodyRule(), FakeState(), FakeCtx()
    ctx.feed(rule, st, "badge.swipe", at=0,
             data={"uid_hash": "29d6b821", "holder": "Ana", "authorized": True, "known": True})
    assert ctx.alerts == []


def test_load_badges_missing_file(tmp_path):
    assert load_badges(tmp_path / "nope.yaml") == {}


def test_rule_missing_authorized_no_alert():
    rule, st, ctx = BadgeVsBodyRule(), FakeState(), FakeCtx()
    ctx.feed(rule, st, "badge.swipe", at=0, data={"uid_hash": "x", "holder": "unknown"})
    assert ctx.alerts == []
