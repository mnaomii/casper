import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
import winlog  # noqa: E402


def ev(rid, eid, lt=None, user="ana"):
    return {"event_id": eid, "record_id": rid, "time_created": 1765011234.0, "logon_type": lt, "target_user": user}


class FakeReader:
    """Each call returns the next (events, newest) pair; then nothing new."""

    def __init__(self, *batches):
        self.batches = list(batches)
        self.calls = []

    def __call__(self, last):
        self.calls.append(last)
        if self.batches:
            return self.batches.pop(0)
        return [], last


def monitor(*batches):
    events = []
    reader = FakeReader(([], 100), *batches)  # first read = starting point
    m = winlog.WinSecurityLogMonitor("DESK-01", "ana", events.append, reader=reader)
    m.tick()
    return m, events, reader


def test_a_failed_logon():
    m, events, _ = monitor(([ev(101, 4625, lt=10)], 101))
    m.tick()
    assert len(events) == 1
    e = events[0]
    assert e["type"] == "auth.attempt" and e["severity"] == "low"
    assert e["title"] == "Windows logon failed for ana"
    assert e["data"] == {"user": "ana", "source_ip": None, "kind": "windows", "password_ok": False,
                         "event_id": 4625, "logon_type": 10}


def test_b_rdp_logon():
    m, events, _ = monitor(([ev(101, 4624, lt=10)], 101))
    m.tick()
    e = events[0]
    assert e["data"]["password_ok"] is True and e["data"]["event_id"] == 4624
    assert e["title"] == "Windows logon for ana (RDP)"


def test_c_network_logon_ignored():
    m, events, _ = monitor(([ev(101, 4624, lt=3), ev(102, 4624, lt=5)], 102))
    m.tick()
    assert events == []


def test_d_no_reemit_and_last_id_passed():
    m, events, reader = monitor(([ev(101, 4624, lt=2)], 101))
    m.tick()
    m.tick()
    m.tick()
    assert len(events) == 1
    assert reader.calls == [None, 100, 101, 101]


def test_d_history_before_start_not_reported():
    events = []
    reader = FakeReader(([ev(5, 4624, lt=10)], 5))
    m = winlog.WinSecurityLogMonitor("DESK-01", "ana", events.append, reader=reader)
    m.tick()
    assert events == [] and m.last_record_id == 5


def test_e_non_windows_reader_never_raises():
    events = []
    m = winlog.WinSecurityLogMonitor("DESK-01", "ana", events.append, reader=lambda last: ([], last))
    for _ in range(3):
        m.tick()
    assert events == []


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_e_real_reader_off_windows():
    assert winlog.read_new_security_events(7) == ([], 7)


def _cfg(**over):
    cfg = dict(desk_agent.DEFAULTS)
    cfg["modules"] = []
    cfg.update(over)
    return cfg


def test_f_ticker_only_when_enabled():
    assert "winlog" not in desk_agent.build_agent(_cfg(windows_security_log=False), "t")._tickers
    agent = desk_agent.build_agent(_cfg(windows_security_log=True), "t")
    assert agent._tickers["winlog"][1] == 2.0


def test_g_logon_type_carried():
    m, events, _ = monitor(([ev(101, 4624, lt=2), ev(102, 4625, lt=7)], 102))
    m.tick()
    assert [e["data"]["logon_type"] for e in events] == [2, 7]


def test_audit_lock_unlock_confirmations():
    m, events, _ = monitor(([ev(101, 4800), ev(102, 4801)], 102))
    m.tick()
    assert [e["type"] for e in events] == ["auth.lock", "auth.unlock"]
    assert events[0]["title"] == "Windows audit confirms lock"
    assert events[0]["data"]["event_id"] == 4800 and events[0]["data"]["by"] == "user"


def test_parse_events_order_filter_and_single_object():
    rows = [
        {"RecordId": 12, "Id": 4624, "TimeCreated": "2026-12-05T08:00:01.500+00:00", "TargetUserName": "ana",
         "LogonType": "10"},
        {"RecordId": 11, "Id": 4625, "TimeCreated": "2026-12-05T08:00:00.000+00:00", "TargetUserName": "-",
         "LogonType": None},
        {"RecordId": 9, "Id": 4624, "TimeCreated": "2026-12-05T07:00:00.000+00:00", "TargetUserName": "old",
         "LogonType": "2"},
        {"RecordId": 13, "Id": 4688, "TimeCreated": "x"},
    ]
    events, newest = winlog.parse_events(json.dumps(rows), 10)
    assert newest == 12
    assert [e["record_id"] for e in events] == [11, 12]
    assert events[0]["target_user"] is None and events[0]["logon_type"] is None
    assert events[1]["logon_type"] == 10 and events[1]["time_created"] == pytest.approx(1796457601.5)
    one, newest = winlog.parse_events(json.dumps(rows[0]), None)
    assert newest == 12 and len(one) == 1
    assert winlog.parse_events("garbage", 4) == ([], 4)
    assert winlog.parse_events("[]", None) == ([], None)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_windows_reader_does_not_raise():
    events, newest = winlog.read_new_security_events(None)
    assert isinstance(events, list)
