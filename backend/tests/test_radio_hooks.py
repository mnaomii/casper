import json
from types import SimpleNamespace

import pytest

from bvl import privacy
from bvl.rules import radio

BSSID = "aa:bb:cc:dd:ee:ff"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("BVL_SALT", "testsalt")
    monkeypatch.setattr(privacy, "load_own_devices",
                        lambda path=None: {"aa:bb:cc:00:00:00": "N0"})
    radio.reset_state()
    t = [0.0]
    monkeypatch.setattr(radio, "_clock", lambda: t[0])
    events = []
    yield t, events.append, events
    radio.reset_state()


def mk(subtype="DEAUTH", addr1="ff:ff:ff:ff:ff:ff", addr3=BSSID, reason=7, node=1):
    return SimpleNamespace(node=node, ts_us=0, subtype=subtype, rssi=-50,
                           addr1=addr1, addr2=BSSID, addr3=addr3, reason=reason)


def feed(env, n, step, **kw):
    t, emit, _ = env
    for _ in range(n):
        radio.handle_mgmt_record(mk(**kw), emit)
        t[0] += step


def test_threshold_and_event_shape(env):
    t, emit, events = env
    for i in range(29):
        t[0] = i * 0.1
        radio.handle_mgmt_record(mk(), emit)
    assert events == []
    t[0] = 2.9
    radio.handle_mgmt_record(mk(), emit)
    assert len(events) == 1
    ev = events[0]
    assert ev["type"] == "radio.deauth_burst" and ev["severity"] == "medium"
    assert "id" not in ev and "ts" not in ev
    d = ev["data"]
    assert d["count"] == 30 and d["bssid_hash"] == "2d15081b"
    assert d["target_hash"] == "broadcast" and d["reasons"] == [7]
    assert d["node"] == 1 and d["window_s"] == 5
    for i in (3.0, 3.1):
        t[0] = i
        radio.handle_mgmt_record(mk(), emit)
    assert len(events) == 1
    t[0] += 6
    feed(env, 30, 0.1)
    assert len(events) == 2


def test_spread_no_event(env):
    feed(env, 30, 0.2)
    assert env[2] == []


def test_mixed_subtypes(env):
    feed(env, 15, 0.1, subtype="DEAUTH")
    feed(env, 15, 0.1, subtype="DISASSOC")
    assert len(env[2]) == 1


def test_own_device_target(env):
    feed(env, 30, 0.01, addr1="aa:bb:cc:00:00:00")
    assert env[2][0]["data"]["target_hash"] == "N0"


def test_separate_bssids(env):
    feed(env, 20, 0.01)
    feed(env, 20, 0.01, addr3="11:22:33:44:55:66")
    assert env[2] == []


def test_privacy(env):
    feed(env, 30, 0.01, addr1="aa:bb:cc:00:00:00")
    radio.handle_mgmtsum_record(
        SimpleNamespace(node=2, ts_us=0, deauth=40, disassoc=5, dropped=0), env[1])
    assert len(env[2]) == 2
    for ev in env[2]:
        text = json.dumps(ev)
        assert privacy.find_raw_macs(text) == []
        assert BSSID not in text


def test_summary(env):
    t, emit, events = env
    radio.handle_mgmtsum_record(
        SimpleNamespace(node=2, ts_us=0, deauth=5, disassoc=0, dropped=0), emit)
    assert events == []
    s = SimpleNamespace(node=2, ts_us=0, deauth=40, disassoc=5, dropped=25)
    radio.handle_mgmtsum_record(s, emit)
    assert len(events) == 1
    d = events[0]["data"]
    assert d["count"] == 45 and d["bssid_hash"] == "unknown" and d["window_s"] == 5
    assert events[0]["title"] == "Deauth burst: 45 frames in 5 s (summary)"
    radio.handle_mgmtsum_record(s, emit)
    assert len(events) == 1


def test_config_defaults(env, monkeypatch):
    monkeypatch.setattr(radio, "DEFAULTS", {"deauth_threshold": 5, "deauth_window_s": 5})
    monkeypatch.setattr(radio, "RULES_YAML", radio.REPO_ROOT / "nope.yaml")
    radio.reset_state()
    feed(env, 5, 0.1)
    assert len(env[2]) == 1


def test_empty_deques_purged(env):
    feed(env, 1, 0.0, addr3="11:22:33:44:55:66")
    env[0][0] = 100
    feed(env, 1, 0.0)
    assert len(radio._windows) == 1


def test_real_records(env):
    from bvl.ingest.parser import MgmtRecord, MgmtSumRecord
    _, emit, events = env
    for _ in range(30):
        radio.handle_mgmt_record(
            MgmtRecord(node=1, ts_us=5, subtype="DEAUTH", rssi=-40, addr1="ff:ff:ff:ff:ff:ff",
                       addr2=BSSID, addr3=BSSID, reason=1), emit)
    assert len(events) == 1
    radio.handle_mgmtsum_record(MgmtSumRecord(node=3, ts_us=0, deauth=31, disassoc=0, dropped=0), emit)
    assert len(events) == 2


def test_invalid_mac_dropped(env):
    _, emit, events = env
    radio.handle_mgmt_record(mk(addr3="zz"), emit)
    assert events == [] and radio._windows == {}
