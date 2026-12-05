import asyncio
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
from desk_agent import DeskAgent, backoff_delay, load_config  # noqa: E402

AGENT_DIR = Path(__file__).resolve().parents[1]


def make_cfg(port: int) -> dict:
    cfg = {k: v for k, v in desk_agent.DEFAULTS.items()}
    cfg["backend_ws"] = f"ws://127.0.0.1:{port}/ws/agent"
    cfg["modules"] = []
    return cfg


class Running:
    """Run an agent in a background thread (as the card prescribes)."""

    def __init__(self, agent: DeskAgent):
        self.agent = agent
        self.thread = threading.Thread(target=lambda: asyncio.run(agent.run()), daemon=True)

    def __enter__(self):
        self.thread.start()
        return self.agent

    def __exit__(self, *exc):
        self.agent.stop()
        self.thread.join(timeout=5)
        assert not self.thread.is_alive(), "agent did not stop"


def new_agent(fb, token="test-token") -> DeskAgent:
    return DeskAgent(make_cfg(fb.port), token, ping_period_s=0.2, backoff=lambda n: 0.1)


def is_hello(m):
    return m.get("kind") == "hello"


def wait_connected(fb, timeout=3.0):
    deadline = time.monotonic() + timeout
    while "DESK-01" not in fb.connected_hosts():
        assert time.monotonic() < deadline, "agent did not connect"
        time.sleep(0.02)


def test_backoff_delay():
    assert [backoff_delay(n) for n in range(7)] == [1, 2, 4, 8, 10, 10, 10]


def test_hello_shape_and_capabilities(fake_backend):
    agent = new_agent(fake_backend)
    agent.register_command("lock", lambda a: (True, "x"))
    agent.register_command("echo", lambda a: (True, "y"))
    with Running(agent):
        hello = fake_backend.wait_for(is_hello, 3)
    assert hello is not None
    assert set(hello) == {"kind", "host", "token", "agent_version", "capabilities"}
    assert hello["agent_version"] == "0.2.0"
    assert hello["host"] == "DESK-01" and hello["token"] == "test-token"
    assert hello["capabilities"] == ["lock", "echo"] == agent.capabilities()


def test_ping_within_one_second(fake_backend):
    with Running(new_agent(fake_backend)):
        assert fake_backend.wait_for(is_hello, 3) is not None
        t0 = time.monotonic()
        assert fake_backend.wait_for(lambda m: m.get("kind") == "ping", 1.0) is not None
        assert time.monotonic() - t0 <= 1.0


def _result_for(fb, cmd_id, timeout=3):
    return fb.wait_for(lambda m: m.get("kind") == "cmd_result" and m.get("cmd_id") == cmd_id, timeout)


def test_cmd_echo_ok(fake_backend):
    agent = new_agent(fake_backend)
    agent.register_command("echo", lambda a: (True, f"echo {a['x']}"))
    with Running(agent):
        wait_connected(fake_backend)
        cmd_id = fake_backend.send_cmd("DESK-01", "echo", {"x": 1})
        res = _result_for(fake_backend, cmd_id)
    assert res == {"kind": "cmd_result", "cmd_id": cmd_id, "ok": True, "detail": "echo 1"}


def test_unknown_command(fake_backend):
    with Running(new_agent(fake_backend)):
        wait_connected(fake_backend)
        cmd_id = fake_backend.send_cmd("DESK-01", "frobnicate")
        res = _result_for(fake_backend, cmd_id)
    assert res["ok"] is False and res["detail"].startswith("unknown command")


def test_handler_raising_keeps_agent_alive(fake_backend):
    agent = new_agent(fake_backend)

    def boom(args):
        raise RuntimeError("boom")

    agent.register_command("boom", boom)
    agent.register_command("echo", lambda a: (True, "still here"))
    with Running(agent):
        wait_connected(fake_backend)
        res = _result_for(fake_backend, fake_backend.send_cmd("DESK-01", "boom"))
        assert res["ok"] is False and "boom" in res["detail"]
        assert res["detail"].startswith("error: RuntimeError")
        res2 = _result_for(fake_backend, fake_backend.send_cmd("DESK-01", "echo"))
        assert res2["ok"] is True


def test_null_args_normalised(fake_backend):
    agent = new_agent(fake_backend)
    agent.register_command("args", lambda a: (True, repr(a)))
    with Running(agent):
        wait_connected(fake_backend)
        cmd_id = fake_backend.send_cmd("DESK-01", "args", None)
        assert _result_for(fake_backend, cmd_id)["detail"] == "{}"


def test_emit_event_arrives(fake_backend):
    agent = new_agent(fake_backend)
    with Running(agent):
        wait_connected(fake_backend)
        agent.emit({"type": "auth.unlock", "title": "t", "data": {"user": "ana"}})
        msg = fake_backend.wait_for(lambda m: m.get("kind") == "event", 3)
    ev = msg["event"]
    assert ev["type"] == "auth.unlock" and ev["data"] == {"user": "ana"}
    assert ev["host"] == "DESK-01" and ev["source"] == "agent:DESK-01"
    assert ev["layer"] == "digital" and ev["severity"] == "info"
    assert "id" not in ev and "ts" not in ev
    assert agent.last_emit_ts("auth.unlock") is not None


def test_emit_before_connect_is_buffered(fake_backend):
    agent = new_agent(fake_backend)
    agent.emit({"type": "auth.lock", "title": "early", "data": {}})
    with Running(agent):
        assert fake_backend.wait_for(lambda m: m.get("kind") == "event", 3) is not None


def test_wrong_token_retries(fake_backend):
    agent = new_agent(fake_backend, token="wrong")
    with Running(agent):
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if sum(1 for m in fake_backend.received if is_hello(m)) >= 2:
                break
            time.sleep(0.05)
    hellos = [m for m in fake_backend.received if is_hello(m)]
    assert len(hellos) >= 2
    assert fake_backend.connected_hosts() == []


def test_backend_restart_reconnects(fake_backend):
    with Running(new_agent(fake_backend)):
        assert fake_backend.wait_for(is_hello, 3) is not None
        fake_backend.stop()
        time.sleep(0.5)
        fake_backend.start()
        deadline = time.monotonic() + 3.0
        while sum(1 for m in fake_backend.received if is_hello(m)) < 2:
            assert time.monotonic() < deadline, "no second hello after backend restart"
            time.sleep(0.05)


def test_ticker_keeps_running_after_exception(fake_backend):
    agent = new_agent(fake_backend)
    calls = []

    def bad():
        calls.append(time.monotonic())
        raise RuntimeError("tick boom")

    agent.add_ticker("t", bad, 0.1)
    with Running(agent):
        deadline = time.monotonic() + 2.0
        while len(calls) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
    assert len(calls) >= 3


def test_duplicate_command_rejected(fake_backend):
    agent = new_agent(fake_backend)
    agent.register_command("x", lambda a: (True, ""))
    try:
        agent.register_command("x", lambda a: (True, ""))
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate command accepted")


def test_load_repo_config():
    cfg = load_config(AGENT_DIR / "agent.yaml")
    assert cfg["host"] == "DESK-01"
    assert cfg["exfil"]["sample_s"] == 1.0
    assert cfg["backend_ws"].startswith("ws://")


def test_load_config_missing_backend_ws(tmp_path):
    p = tmp_path / "a.yaml"
    p.write_text("host: X\n", encoding="utf-8")
    try:
        load_config(p)
    except ValueError as exc:
        assert "missing backend_ws" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_load_env(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        '# comment\n\nBVL_TEST_A="quoted"\nBVL_TEST_B=plain\nBVL_TEST_C=keep\n', encoding="utf-8")
    monkeypatch.delenv("BVL_TEST_A", raising=False)
    monkeypatch.delenv("BVL_TEST_B", raising=False)
    monkeypatch.setenv("BVL_TEST_C", "existing")
    desk_agent.load_env(tmp_path)
    import os
    assert os.environ["BVL_TEST_A"] == "quoted"
    assert os.environ["BVL_TEST_B"] == "plain"
    assert os.environ["BVL_TEST_C"] == "existing"
    monkeypatch.delenv("BVL_TEST_A")
    monkeypatch.delenv("BVL_TEST_B")


def test_main_without_token(tmp_path, monkeypatch, capsys):
    cfgp = tmp_path / "a.yaml"
    cfgp.write_text("backend_ws: ws://127.0.0.1:1/ws/agent\ntoken_env: BVL_TOKEN_NOPE_TEST\n", encoding="utf-8")
    monkeypatch.delenv("BVL_TOKEN_NOPE_TEST", raising=False)
    assert desk_agent.main(["--config", str(cfgp)]) == 2
    assert "missing (set it in .env)" in capsys.readouterr().err
