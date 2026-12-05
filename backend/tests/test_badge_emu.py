"""Emulated badge reader (card D1.6): a tap must equal the parsed BADGE line, plus a label."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import bvl.rules.badge_vs_body as bvb
from app import create_app
from bvl import badge_emu
from bvl.ingest.parser import parse_line
from bvl.rules.badge_vs_body import BadgeVsBodyRule, handle_badge_record
from fakes_d import FakeCtx, FakeState

REPO_ROOT = Path(__file__).resolve().parents[2]
AUTH = {"Authorization": "Bearer t"}
CFG = {"badge_vs_body": {"badge_window_s": 10, "tailgate_window_s": 8}}


@pytest.fixture(autouse=True)
def badges(monkeypatch, tmp_path):
    p = tmp_path / "badges.yaml"
    shutil.copy(REPO_ROOT / "config" / "badges.yaml", p)
    monkeypatch.setattr(bvb, "BADGES_PATH", p)
    return p


def _tap(card):
    out = []
    badge_emu.tap(card, lambda ev: out.append(ev) or ev)
    return out


def _parsed(uid):
    out = []
    handle_badge_record(parse_line(f"BADGE,0,123,{uid}"), out.append)
    return out


def test_cards_cover_authorized_unauthorized_unknown():
    cards = {c["id"]: c for c in badge_emu.demo_cards()}
    assert cards["ana"]["authorized"] is True
    assert cards["mihai"]["known"] is True and cards["mihai"]["authorized"] is False
    assert cards["unknown"]["known"] is False
    assert badge_emu.UNKNOWN_CARD_UID not in bvb.load_badges()


def test_public_cards_hide_raw_uid():
    dumped = json.dumps(badge_emu.public_cards())
    for c in badge_emu.demo_cards():
        assert c["uid"] not in dumped


def test_badge_line_is_what_the_parser_accepts():
    assert badge_emu.badge_line("04:a1:b2:c3", 123) == "BADGE,0,123,04A1B2C3"
    assert parse_line(badge_emu.badge_line("04A1B2C3", 123)) is not None


@pytest.mark.parametrize("card,uid", [("ana", "04A1B2C3"), ("mihai", "5E7D0C21"), ("unknown", "0BADCA4D")])
def test_tap_equals_parsed_line_plus_label(card, uid):
    (emu,), (real,) = _tap(card), _parsed(uid)
    assert emu["data"] == {**real["data"], "emulated": True}
    assert emu["title"] == real["title"].replace("Badge swipe:", "Badge swipe (emulated):")
    assert {k: v for k, v in emu.items() if k not in ("data", "title")} == \
        {k: v for k, v in real.items() if k not in ("data", "title")}
    assert uid not in json.dumps(emu)


def test_unknown_card_id_raises():
    with pytest.raises(KeyError):
        badge_emu.tap("nobody", lambda ev: ev)


def _run(steps):
    rule, st, ctx = BadgeVsBodyRule(), FakeState(), FakeCtx(cfg=CFG)
    for t, typ, data in steps:
        ctx.feed(rule, st, typ, at=t, zone="door", data=data)
        if typ == "door.cross":
            st.occupancy += 1
    return [a["type"] for a in ctx.alerts]


def cross(occ):
    return {"direction": "in", "confidence": 0.9, "occupancy_after": occ}


def test_rules_normal_tailgate_denied_with_emulated_swipes():
    ana = _tap("ana")[0]["data"]
    assert _run([(0, "badge.swipe", ana), (2, "door.cross", cross(1))]) == []
    assert _run([(0, "badge.swipe", ana), (2, "door.cross", cross(1)), (4, "door.cross", cross(2))]) == \
        ["alert.tailgate"]
    assert _run([(0, "badge.swipe", _tap("unknown")[0]["data"])]) == ["alert.badge_denied"]
    assert _run([(0, "badge.swipe", _tap("mihai")[0]["data"])]) == ["alert.badge_denied"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    root = tmp_path / "root"
    (root / "dashboard").mkdir(parents=True)
    (root / ".env").write_text("BVL_TOKEN=t\n")
    (root / "dashboard" / "badge.html").write_text("<!--BVL_TOKEN_SCRIPT-->")
    return TestClient(create_app(root=root, start_background=False))


def test_api_cards_and_tap(client):
    cards = client.get("/api/badge/cards").json()["cards"]
    assert [c["id"] for c in cards] == ["ana", "bogdan", "mihai", "unknown"]
    assert all("uid" not in c for c in cards)
    assert client.post("/api/badge/tap", json={"card": "ana"}).status_code == 401
    r = client.post("/api/badge/tap", json={"card": "ana"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["holder"] == "Ana" and r.json()["authorized"] is True
    ev = [e for e in client.get("/api/events").json() if e["type"] == "badge.swipe"][-1]
    assert ev["id"] == r.json()["id"] and ev["source"] == "badge" and ev["data"]["emulated"] is True
    assert client.post("/api/badge/tap", json={"card": "nobody"}, headers=AUTH).status_code == 404


def test_api_tap_refused_in_replay(client):
    client.app.state.rt.state.set_mode("replay")
    assert client.post("/api/badge/tap", json={"card": "ana"}, headers=AUTH).status_code == 409


def test_badge_page_gets_token(client):
    assert 'window.BVL_TOKEN="t"' in client.get("/badge.html").text
