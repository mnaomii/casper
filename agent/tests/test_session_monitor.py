import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
from session_monitor import SessionMonitor, logonui_running  # noqa: E402


class Rig:
    def __init__(self, locked=False, lock_ts=None):
        self.t = [0.0]
        self.state = [locked]
        self.lock_ts = [lock_ts]
        self.events = []
        self.sm = SessionMonitor("DESK-01", "ana", self.events.append, lambda: self.lock_ts[0],
                                 probe=lambda: self.state[0], clock=lambda: self.t[0])

    def at(self, t, state=None):
        self.t[0] = t
        if state is not None:
            self.state[0] = state
        self.sm.tick()
        return list(self.events)


def test_first_tick_emits_nothing():
    r = Rig(locked=True)
    assert r.at(0.0) == []
    assert r.sm.locked is True


def test_lock_debounced_by_user():
    r = Rig()
    r.at(0.0)
    assert r.at(0.5, True) == []
    assert r.at(1.0) == []
    evs = r.at(1.5)
    assert len(evs) == 1
    ev = evs[0]
    assert ev["type"] == "auth.lock" and ev["data"] == {"user": "ana", "by": "user"}
    assert ev["title"] == "DESK-01 locked (by user)"


def test_lock_by_bvl():
    r = Rig()
    r.at(0.0)
    r.at(0.5, True)
    r.lock_ts[0] = 0.5  # lock command 1.0 s before the commit at 1.5
    r.at(1.0)
    evs = r.at(1.5)
    assert evs[-1]["data"]["by"] == "bvl"


def test_old_lock_cmd_is_user():
    r = Rig(lock_ts=-10.0)
    r.at(0.0)
    r.at(0.5, True)
    r.at(1.0)
    assert r.at(1.5)[-1]["data"]["by"] == "user"


def test_unlock_event():
    r = Rig(locked=True)
    r.at(0.0)
    r.at(0.5, False)
    r.at(1.0)
    evs = r.at(1.5)
    assert len(evs) == 1
    assert evs[0]["type"] == "auth.unlock" and evs[0]["data"] == {"user": "ana"}


def test_flicker_ignored():
    r = Rig()
    r.at(0.0)
    r.at(0.5, True)
    r.at(1.0, False)
    r.at(1.5)
    r.at(2.0)
    assert r.events == []


def test_no_duplicate_emits():
    r = Rig()
    r.at(0.0)
    r.at(0.5, True)
    r.at(1.5)
    for t in (2.0, 2.5, 3.0, 10.0):
        r.at(t)
    assert len(r.events) == 1


def test_logonui_running_is_bool_and_safe():
    assert isinstance(logonui_running(), bool)


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_logonui_false_off_windows():
    assert logonui_running() is False


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_logonui_false_while_unlocked():
    assert logonui_running() is False


def test_build_agent_has_session_ticker():
    cfg = dict(desk_agent.DEFAULTS)
    cfg["backend_ws"] = "ws://127.0.0.1:1/ws/agent"
    cfg["modules"] = []
    agent = desk_agent.build_agent(cfg, "t")
    assert agent._tickers["session"][1] == 0.5
