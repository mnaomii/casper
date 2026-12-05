import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from bvl.privacy import find_raw_macs, hash_mac  # noqa: E402
from radio import ap_scanner  # noqa: E402
from radio.ap_scanner import Ap  # noqa: E402

OURS = "aa:bb:cc:dd:ee:ff"
CLONE = "de:ad:be:ef:00:01"
PROTECTED = [{"ssid": "BVL-Corp", "known_bssids": ["AA:BB:CC:DD:EE:FF"], "security": "WPA2-Personal"}]


@pytest.fixture(autouse=True)
def salt(monkeypatch):
    monkeypatch.setenv("BVL_SALT", "testsalt")


def ap(bssid=OURS, sec="WPA2-Personal", ssid="BVL-Corp"):
    return Ap(ssid, bssid, 6, sec, -40)


def test_freq_to_channel():
    f = ap_scanner.freq_to_channel
    assert f(2437000) == 6 and f(2412) == 1 and f(2462000) == 11
    assert f(5180000) == 36 and f(0) == 0 and f(2484) == 14


def test_akm_to_security():
    a = ap_scanner.akm_to_security
    assert a([]) == "Open" and a([0]) == "Open"
    assert a([4]) == "WPA2-Personal" and a([2]) == "WPA-Personal" and a([5]) == "Unknown"


def test_evaluate_rules():
    ev = ap_scanner.evaluate_aps
    assert ev([ap()], PROTECTED) == []
    assert [r["reason"] for r in ev([ap(CLONE)], PROTECTED)] == ["unknown_bssid"]
    assert [r["reason"] for r in ev([ap(sec="Open")], PROTECTED)] == ["weaker_security"]
    assert [r["reason"] for r in ev([ap(CLONE, "Open")], PROTECTED)] == ["unknown_bssid"]
    assert ev([ap(CLONE, ssid="Cafe")], PROTECTED) == []
    assert ev([ap(CLONE, ssid="bvl-corp")], PROTECTED) == []
    assert ev([ap(sec="Unknown")], PROTECTED) == []


def test_to_event_hashes_only():
    rogue = ap_scanner.evaluate_aps([ap(CLONE)], PROTECTED)[0]
    event = ap_scanner.to_event(rogue)
    assert event["type"] == "radio.rogue_ap"
    assert event["data"]["bssid_hash"] == hash_mac(CLONE)
    assert event["data"]["expected_bssids"] == ["2d15081b"]
    assert find_raw_macs(json.dumps(event)) == []


def test_to_summary_hashes_only():
    s = ap_scanner.to_summary([ap(), ap(CLONE)], PROTECTED, {})
    assert [x["known"] for x in s] == [True, False]
    assert s[0]["bssid_hash"] == hash_mac(OURS)
    assert find_raw_macs(json.dumps(s)) == []


def test_main_once_dry_run(monkeypatch, capsys):
    monkeypatch.setattr(ap_scanner, "load_protected", lambda: PROTECTED)
    monkeypatch.setattr(ap_scanner, "scan_pywifi", lambda wait_s=4.0: [ap(CLONE)])
    assert ap_scanner.main(["--once", "--dry-run", "--backend", "pywifi"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["type"] == "radio.rogue_ap"


def test_dedupe_and_404_aps(monkeypatch, capsys):
    monkeypatch.setattr(ap_scanner, "load_protected", lambda: PROTECTED)
    monkeypatch.setattr(ap_scanner, "scan_pywifi", lambda wait_s=4.0: [ap(CLONE)])
    calls = []

    def post(url, payload, token):
        calls.append((url, payload))
        return 404 if url.endswith("/api/radio/aps") else 200

    t = {"now": 0.0}
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        t["now"] += 25
        if len(sleeps) == 3:  # 3 scans: t=0, 25, 50 -> still inside 60 s
            raise KeyboardInterrupt

    rc = ap_scanner.main(["--backend", "pywifi"], post=post, sleep=sleep, clock=lambda: t["now"])
    assert rc == 0
    events = [c for c in calls if c[0].endswith("/api/events")]
    summaries = [c for c in calls if c[0].endswith("/api/radio/aps")]
    assert len(events) == 1 and len(summaries) == 3
    assert find_raw_macs(json.dumps(calls)) == []


def test_scan_wlanapi_missing_module_returns_empty(monkeypatch):
    monkeypatch.setitem(sys.modules, "radio.wlanapi_scan", None)  # force ImportError
    monkeypatch.setitem(sys.modules, "wlanapi_scan", None)
    assert ap_scanner.scan_wlanapi() == []
