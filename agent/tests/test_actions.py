import asyncio
import ctypes
import sys
import threading
import time
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import actions  # noqa: E402
import desk_agent  # noqa: E402


def _fake_windll(monkeypatch, result):
    fake = types.SimpleNamespace(user32=types.SimpleNamespace(LockWorkStation=lambda: result))
    monkeypatch.setattr(ctypes, "windll", fake, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_lock_not_supported_off_windows():
    assert actions.lock_workstation() == (False, "lock not supported on this OS")


def test_lock_success_with_fake_windll(monkeypatch):
    _fake_windll(monkeypatch, 1)
    assert actions.lock_workstation() == (True, "workstation locked")


def test_lock_failure_with_fake_windll(monkeypatch):
    _fake_windll(monkeypatch, 0)
    monkeypatch.setattr(ctypes, "GetLastError", lambda: 5, raising=False)

    def no_rundll(*a, **k):
        raise OSError("no rundll32 here")

    monkeypatch.setattr(actions.subprocess, "run", no_rundll)
    ok, detail = actions.lock_workstation()
    assert ok is False
    assert detail == "LockWorkStation failed (error 5)"


def _cfg(port=1):
    cfg = dict(desk_agent.DEFAULTS)
    cfg["backend_ws"] = f"ws://127.0.0.1:{port}/ws/agent"
    cfg["modules"] = []
    return cfg


def test_cmd_lock_sets_last_lock_ts(monkeypatch):
    monkeypatch.setattr(actions, "lock_workstation", lambda: (True, "workstation locked"))
    agent = desk_agent.build_agent(_cfg(), "t")
    assert agent.last_lock_cmd_ts is None
    before = time.time()
    assert agent._commands["lock"]({}) == (True, "workstation locked")
    assert agent.last_lock_cmd_ts is not None and agent.last_lock_cmd_ts >= before


def test_cmd_lock_failure_keeps_ts_none(monkeypatch):
    monkeypatch.setattr(actions, "lock_workstation", lambda: (False, "nope"))
    agent = desk_agent.build_agent(_cfg(), "t")
    assert agent._commands["lock"]({}) == (False, "nope")
    assert agent.last_lock_cmd_ts is None


def test_lock_via_fake_backend(fake_backend, monkeypatch):
    monkeypatch.setattr(actions, "lock_workstation", lambda: (False, "lock not supported on this OS"))
    agent = desk_agent.build_agent(_cfg(fake_backend.port), "test-token")
    agent._ping_period_s = 0.2
    agent._backoff = lambda n: 0.1
    t = threading.Thread(target=lambda: asyncio.run(agent.run()), daemon=True)
    t.start()
    try:
        hello = fake_backend.wait_for(lambda m: m.get("kind") == "hello", 3)
        assert hello is not None and "lock" in hello["capabilities"]
        deadline = time.monotonic() + 3
        while "DESK-01" not in fake_backend.connected_hosts():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        cmd_id = fake_backend.send_cmd("DESK-01", "lock")
        res = fake_backend.wait_for(lambda m: m.get("kind") == "cmd_result" and m.get("cmd_id") == cmd_id, 3)
        assert res["ok"] is False and res["detail"] == "lock not supported on this OS"
    finally:
        agent.stop()
        t.join(5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_lock_callable_on_windows():
    # Never call it for real in tests: it would lock the machine running them.
    assert callable(actions.lock_workstation)
