import asyncio
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
import procctl  # noqa: E402


@pytest.fixture
def child():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        yield p
    finally:
        try:
            psutil.Process(p.pid).resume()
        except psutil.Error:
            pass
        p.kill()
        p.wait(10)
        procctl.SUSPENDED.discard(p.pid)


def _wait_status(pid, wanted, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if psutil.Process(pid).status() in wanted:
            return True
        time.sleep(0.05)
    return False


def test_suspend_and_resume_child(child):
    ok, detail = procctl.suspend_pid(child.pid)
    assert ok is True, detail
    assert detail.startswith(f"suspended pid {child.pid} (")
    assert child.pid in procctl.SUSPENDED
    if sys.platform != "win32":
        assert _wait_status(child.pid, {psutil.STATUS_STOPPED})
    ok, detail = procctl.resume_pid(child.pid)
    assert ok is True, detail
    assert detail.startswith(f"resumed pid {child.pid} (")
    assert child.pid not in procctl.SUSPENDED


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_windows_status_stopped_then_running(child):
    assert procctl.suspend_pid(child.pid)[0]
    assert _wait_status(child.pid, {psutil.STATUS_STOPPED})
    assert procctl.resume_pid(child.pid)[0]
    assert _wait_status(child.pid, {psutil.STATUS_RUNNING, psutil.STATUS_SLEEPING})


@pytest.mark.parametrize("pid", [0, 1, 4, 9])
def test_low_pids_refused(pid):
    ok, detail = procctl.suspend_pid(pid)
    assert ok is False
    assert detail == f"refused: critical process {pid}"


def test_own_pid_refused():
    ok, detail = procctl.suspend_pid(os.getpid(), own_pid=os.getpid())
    assert ok is False and detail.startswith("refused: critical process")


def test_own_pid_default_refused():
    ok, detail = procctl.suspend_pid(os.getpid())
    assert ok is False and detail.startswith("refused: critical process")


def test_protected_name_refused_case_insensitive(monkeypatch):
    calls = []

    class FakeProc:
        def __init__(self, pid):
            self.pid = pid

        def name(self):
            return "LSASS.EXE"

        def suspend(self):
            calls.append(self.pid)

    monkeypatch.setattr(procctl.psutil, "Process", FakeProc)
    ok, detail = procctl.suspend_pid(1234, own_pid=99)
    assert ok is False
    assert detail == "refused: critical process LSASS.EXE"
    assert calls == []
    assert 1234 not in procctl.SUSPENDED


def test_no_such_process():
    assert procctl.suspend_pid(4_000_000) == (False, "no such process 4000000")
    assert procctl.resume_pid(4_000_000) == (False, "no such process 4000000")


def test_access_denied_on_name(monkeypatch):
    class DeniedProc:
        def __init__(self, pid):
            self.pid = pid

        def name(self):
            raise psutil.AccessDenied(self.pid)

    monkeypatch.setattr(procctl.psutil, "Process", DeniedProc)
    assert procctl.suspend_pid(4321, own_pid=99) == (False, "access denied 4321")
    assert procctl.resume_pid(4321) == (False, "access denied 4321")


def _cfg(port=1):
    cfg = dict(desk_agent.DEFAULTS)
    cfg["backend_ws"] = f"ws://127.0.0.1:{port}/ws/agent"
    cfg["modules"] = []
    return cfg


@pytest.mark.parametrize("args", [{}, {"pid": "12"}, {"pid": None}, {"pid": True}, {"pid": 1.5}, None])
def test_handler_rejects_bad_pid(args):
    agent = desk_agent.build_agent(_cfg(), "t")
    for name in ("suspend", "resume"):
        assert agent._commands[name](args) == (False, "missing or invalid pid")


def test_handler_refuses_agent_itself():
    agent = desk_agent.build_agent(_cfg(), "t")
    ok, detail = agent._commands["suspend"]({"pid": os.getpid()})
    assert ok is False and detail.startswith("refused: critical process")


def test_suspend_via_fake_backend(fake_backend, child):
    agent = desk_agent.build_agent(_cfg(fake_backend.port), "test-token")
    agent._ping_period_s = 0.2
    agent._backoff = lambda n: 0.1
    t = threading.Thread(target=lambda: asyncio.run(agent.run()), daemon=True)
    t.start()
    try:
        hello = fake_backend.wait_for(lambda m: m.get("kind") == "hello", 3)
        assert hello is not None
        assert "suspend" in hello["capabilities"] and "resume" in hello["capabilities"]
        deadline = time.monotonic() + 3
        while "DESK-01" not in fake_backend.connected_hosts():
            assert time.monotonic() < deadline
            time.sleep(0.02)

        def result(cmd_id):
            return fake_backend.wait_for(lambda m: m.get("kind") == "cmd_result" and m.get("cmd_id") == cmd_id, 3)

        res = result(fake_backend.send_cmd("DESK-01", "suspend", {"pid": child.pid}))
        assert res["ok"] is True, res
        res = result(fake_backend.send_cmd("DESK-01", "suspend", {}))
        assert res["ok"] is False and res["detail"] == "missing or invalid pid"
        res = result(fake_backend.send_cmd("DESK-01", "resume", {"pid": child.pid}))
        assert res["ok"] is True, res
    finally:
        agent.stop()
        t.join(5)
