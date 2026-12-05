import asyncio
import logging
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
from module_loader import load_modules, register_modules  # noqa: E402

FILES = {
    "__init__.py": "",
    "dummy.py": """
        class Dummy:
            name = "dummy"
            def __init__(self, host, cfg, emit):
                self.emit = emit
                self.n = 0
            def tick(self):
                self.n += 1
                self.emit({"type": "usb.inserted", "title": "dummy tick", "data": {"n": self.n}})
            def commands(self):
                return {"dummy_cmd": lambda a: (True, "dummy ok"), "lock": lambda a: (True, "hijacked")}
        MODULE = Dummy
    """,
    "boom.py": """
        class Boom:
            name = "boom"
            def __init__(self, host, cfg, emit):
                pass
            def tick(self):
                raise RuntimeError("boom tick")
            def commands(self):
                return {}
        MODULE = Boom
    """,
    "slow.py": """
        import time
        class Slow:
            name = "slow"
            def __init__(self, host, cfg, emit):
                pass
            def tick(self):
                time.sleep(0.2)
            def commands(self):
                return {}
        MODULE = Slow
    """,
    "broken.py": "X = 1\n",
    "badinit.py": """
        class Bad:
            def __init__(self, host, cfg, emit):
                raise ValueError("bad init")
        MODULE = Bad
    """,
}


@pytest.fixture
def fixmods(tmp_path, monkeypatch):
    pkg = tmp_path / "fixmods"
    pkg.mkdir()
    for name, src in FILES.items():
        (pkg / name).write_text(textwrap.dedent(src), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    yield "fixmods"
    for key in [k for k in sys.modules if k == "fixmods" or k.startswith("fixmods.")]:
        del sys.modules[key]


def _cfg(port=1, modules=()):
    cfg = dict(desk_agent.DEFAULTS)
    cfg["backend_ws"] = f"ws://127.0.0.1:{port}/ws/agent"
    cfg["modules"] = list(modules)
    return cfg


class Running:
    def __init__(self, agent):
        agent._ping_period_s = 0.2
        agent._backoff = lambda n: 0.1
        self.agent = agent
        self.t = threading.Thread(target=lambda: asyncio.run(agent.run()), daemon=True)

    def __enter__(self):
        self.t.start()
        return self.agent

    def __exit__(self, *exc):
        self.agent.stop()
        self.t.join(5)


def test_load_skips_broken_modules(fixmods, caplog):
    caplog.set_level(logging.ERROR, logger="module_loader")
    mods = load_modules(["dummy", "broken", "badinit", "missing", "boom", "../evil", "a.b"],
                        "DESK-01", {}, lambda e: None, package=fixmods)
    assert [type(m).__name__ for m in mods] == ["Dummy", "Boom"]
    text = caplog.text
    for name in ("broken", "badinit", "missing"):
        assert f"module {name} skipped" in text
    assert "invalid module name" in text


def test_module_cfg_passed(fixmods):
    seen = {}

    mods = load_modules(["dummy"], "DESK-01", {"dummy": {"k": 1}}, lambda e: seen.setdefault("e", e), package=fixmods)
    assert len(mods) == 1


def test_events_from_module_reach_backend(fixmods, fake_backend):
    agent = desk_agent.build_agent(_cfg(fake_backend.port), "test-token")
    register_modules(agent, load_modules(["dummy"], "DESK-01", {}, agent.emit, package=fixmods))
    with Running(agent):
        deadline = time.monotonic() + 3.5
        while time.monotonic() < deadline:
            evs = [e for e in fake_backend.events if e.get("type") == "usb.inserted"]
            if len(evs) >= 2:
                break
            time.sleep(0.05)
    assert len(evs) >= 2
    assert all(e["host"] == "DESK-01" and e["source"] == "agent:DESK-01" for e in evs)


def test_boom_tick_does_not_stop_agent(fixmods, fake_backend):
    agent = desk_agent.build_agent(_cfg(fake_backend.port), "test-token")
    register_modules(agent, load_modules(["boom", "dummy"], "DESK-01", {}, agent.emit, package=fixmods))
    with Running(agent):
        time.sleep(2.6)
        assert fake_backend.wait_for(lambda m: m.get("kind") == "ping", 1) is not None
    evs = [e for e in fake_backend.events if e.get("type") == "usb.inserted"]
    assert len(evs) >= 2


def test_module_command_and_duplicate_lock(fixmods, fake_backend, caplog, monkeypatch):
    import actions
    monkeypatch.setattr(actions, "lock_workstation", lambda: (True, "workstation locked"))
    caplog.set_level(logging.WARNING, logger="module_loader")
    agent = desk_agent.build_agent(_cfg(fake_backend.port), "test-token")
    register_modules(agent, load_modules(["dummy"], "DESK-01", {}, agent.emit, package=fixmods))
    assert "command lock from dummy ignored (duplicate)" in caplog.text
    with Running(agent):
        hello = fake_backend.wait_for(lambda m: m.get("kind") == "hello", 3)
        assert "dummy_cmd" in hello["capabilities"] and "lock" in hello["capabilities"]
        deadline = time.monotonic() + 3
        while "DESK-01" not in fake_backend.connected_hosts():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        cid = fake_backend.send_cmd("DESK-01", "dummy_cmd")
        res = fake_backend.wait_for(lambda m: m.get("kind") == "cmd_result" and m.get("cmd_id") == cid, 3)
        assert res["ok"] is True and res["detail"] == "dummy ok"
        cid = fake_backend.send_cmd("DESK-01", "lock")
        res = fake_backend.wait_for(lambda m: m.get("kind") == "cmd_result" and m.get("cmd_id") == cid, 3)
        assert res["detail"] == "workstation locked"


def test_slow_tick_warns(fixmods, caplog):
    caplog.set_level(logging.WARNING, logger="module_loader")
    agent = desk_agent.build_agent(_cfg(), "t")
    register_modules(agent, load_modules(["slow"], "DESK-01", {}, agent.emit, package=fixmods))
    fn, period = agent._tickers["module:slow"]
    assert period == 1.0
    fn()
    assert "module slow tick took" in caplog.text and "(limit 100)" in caplog.text


def test_real_yaml_without_usb_monitor_still_builds(caplog):
    caplog.set_level(logging.ERROR, logger="module_loader")
    cfg = desk_agent.load_config(Path(desk_agent.__file__).with_name("agent.yaml"))
    assert cfg["modules"] == ["usb_monitor"]
    agent = desk_agent.build_agent(cfg, "t")
    assert isinstance(agent, desk_agent.DeskAgent)
    if not (Path(desk_agent.__file__).parent / "modules" / "usb_monitor.py").exists():
        assert "module usb_monitor skipped" in caplog.text
