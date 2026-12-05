import asyncio
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
import isolation  # noqa: E402
import procctl  # noqa: E402

SOC = "192.168.43.10"
SAVED = [
    {"Name": "Domain", "Enabled": "True", "DefaultOutboundAction": "NotConfigured"},
    {"Name": "Private", "Enabled": "True", "DefaultOutboundAction": "Allow"},
    {"Name": "Public", "Enabled": "False", "DefaultOutboundAction": "Allow"},
]


class FakeFirewall:
    """Fake PowerShell runner that keeps a tiny firewall model so verification is meaningful."""

    def __init__(self, profiles=SAVED, apply_restore=True):
        self.scripts = []
        self.actions = {p["Name"]: p["DefaultOutboundAction"] for p in profiles}
        self.read_out = json.dumps(profiles)
        self.bvl_rules = 0
        self.apply_restore = apply_restore

    def __call__(self, script, timeout=20.0):
        self.scripts.append(script)
        if "Measure-Object" in script:  # release verification
            data = [{"Name": n, "DefaultOutboundAction": a} for n, a in self.actions.items()]
            return 0, json.dumps(data) + "\r\n" + str(self.bvl_rules) + "\r\n", ""
        if script.startswith("Get-NetFirewallProfile"):
            return 0, self.read_out, ""
        if "New-NetFirewallRule" in script:  # isolate change
            self.bvl_rules = 1
            for n in self.actions:
                self.actions[n] = "Block"
            return 0, "", ""
        if self.apply_restore:  # restore script
            for line in script.splitlines():
                if line.startswith("Set-NetFirewallProfile -Profile "):
                    w = line.split()
                    self.actions[w[2]] = w[-1]
                if line.startswith("Remove-NetFirewallRule -Group 'BVL'"):
                    self.bvl_rules = 0
        return 0, "", ""


def make(tmp_path, fw):
    return isolation.Isolation(SOC, state_path=tmp_path / "state.json", runner=fw,
                               probe=lambda ip, port: True, clock=lambda: 1765011234.5)


def _state(tmp_path):
    return json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))


def test_a_release_restores_saved_values_rule_removed_last(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps({"usbstor_start_prev": 3}), encoding="utf-8")
    fw = FakeFirewall()
    iso = make(tmp_path, fw)
    assert iso.isolate({})[0]
    ok, detail = iso.release({})
    assert ok is True
    assert detail == "released: Domain=NotConfigured Private=Allow Public=Allow, BVL rules removed"
    restore = fw.scripts[2]
    assert "Set-NetFirewallProfile -Profile Domain -Enabled True -DefaultOutboundAction NotConfigured" in restore
    assert "Set-NetFirewallProfile -Profile Public -Enabled False -DefaultOutboundAction Allow" in restore
    last_set = max(i for i, ln in enumerate(restore.splitlines()) if ln.startswith("Set-NetFirewallProfile"))
    remove = restore.splitlines().index("Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue")
    assert remove > last_set
    state = _state(tmp_path)
    assert "firewall_profiles" not in state and "isolated_at" not in state
    assert state["usbstor_start_prev"] == 3
    assert not iso.is_isolated()


def test_b_not_isolated_runner_not_called(tmp_path):
    fw = FakeFirewall()
    assert make(tmp_path, fw).release({}) == (True, "not isolated (nothing to release)")
    assert fw.scripts == []


def test_c_verification_mismatch_keeps_state(tmp_path):
    fw = FakeFirewall(apply_restore=False)  # restore "runs" but the policy stays Block
    iso = make(tmp_path, fw)
    assert iso.isolate({})[0]
    ok, detail = iso.release({})
    assert ok is False
    assert detail.startswith("release incomplete: Domain=Block (expected NotConfigured)")
    assert "1 BVL rule(s) left" in detail and detail.endswith("run agent\\release.ps1")
    assert iso.is_isolated()
    assert _state(tmp_path)["firewall_profiles"] == SAVED


def test_c_verify_unreadable(tmp_path):
    fw = FakeFirewall()
    iso = make(tmp_path, fw)
    assert iso.isolate({})[0]
    iso.runner = lambda script, timeout=20.0: (0, "garbage", "") if "Measure-Object" in script else (0, "", "")
    ok, detail = iso.release({})
    assert ok is False and "release incomplete" in detail
    assert iso.is_isolated()


@pytest.fixture
def stopped_child():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        assert procctl.suspend_pid(p.pid)[0]
        yield p
    finally:
        try:
            psutil.Process(p.pid).resume()
        except psutil.Error:
            pass
        p.kill()
        p.wait(10)
        procctl.SUSPENDED.discard(p.pid)


def _status(pid):
    deadline = time.monotonic() + 3
    st = psutil.Process(pid).status()
    while st == psutil.STATUS_STOPPED and time.monotonic() < deadline:
        time.sleep(0.05)
        st = psutil.Process(pid).status()
    return st


def test_d_resume_suspended_true(tmp_path, stopped_child):
    fw = FakeFirewall()
    iso = make(tmp_path, fw)
    assert iso.isolate({})[0]
    ok, detail = iso.release({"resume_suspended": True})
    assert ok is True
    assert f"resumed pids [{stopped_child.pid}]" in detail
    assert stopped_child.pid not in procctl.SUSPENDED
    if sys.platform != "win32":
        assert _status(stopped_child.pid) != psutil.STATUS_STOPPED


@pytest.mark.parametrize("args", [{}, {"resume_suspended": False}, {"resume_suspended": "yes"}])
def test_d_resume_absent_or_false_leaves_stopped(tmp_path, stopped_child, args):
    iso = make(tmp_path, FakeFirewall())
    assert iso.isolate({})[0]
    ok, detail = iso.release(args)
    assert ok is True and "resumed" not in detail
    assert stopped_child.pid in procctl.SUSPENDED
    if sys.platform != "win32":
        assert psutil.Process(stopped_child.pid).status() == psutil.STATUS_STOPPED


def test_d_resume_when_not_isolated(tmp_path, stopped_child):
    ok, detail = make(tmp_path, FakeFirewall()).release({"resume_suspended": True})
    assert ok is True
    assert detail == f"not isolated (nothing to release), resumed pids [{stopped_child.pid}]"


def test_e_tampered_value_replaced(tmp_path):
    tampered = [dict(SAVED[0]), dict(SAVED[1]), dict(SAVED[2])]
    tampered[1]["DefaultOutboundAction"] = "Allow; Remove-Item C:\\ -Recurse"
    tampered[2]["Enabled"] = "$(evil)"
    (tmp_path / "state.json").write_text(
        json.dumps({"firewall_profiles": tampered, "isolated_at": 1.0}), encoding="utf-8")
    fw = FakeFirewall()
    ok, detail = make(tmp_path, fw).release({})
    assert ok is True
    restore = fw.scripts[0]
    assert "Remove-Item" not in restore and "evil" not in restore
    assert "Set-NetFirewallProfile -Profile Private -Enabled True -DefaultOutboundAction Allow" in restore
    assert "Set-NetFirewallProfile -Profile Public -Enabled True -DefaultOutboundAction Allow" in restore
    assert "Private: invalid saved value replaced by Enabled True / Allow" in detail
    assert "Public: invalid saved value replaced" in detail


def test_e_isolated_without_saved_profiles(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps({"isolated_at": 1.0}), encoding="utf-8")
    fw = FakeFirewall()
    ok, detail = make(tmp_path, fw).release({})
    assert ok is True and "no saved firewall state" in detail
    assert detail.startswith("released: Domain=Allow Private=Allow Public=Allow")


def test_f_release_twice(tmp_path):
    fw = FakeFirewall()
    iso = make(tmp_path, fw)
    assert iso.isolate({})[0]
    assert iso.release({})[0]
    n = len(fw.scripts)
    assert iso.release({}) == (True, "not isolated (nothing to release)")
    assert len(fw.scripts) == n


def test_f_release_after_restart(tmp_path):
    fw = FakeFirewall()
    assert make(tmp_path, fw).isolate({})[0]
    ok, detail = make(tmp_path, fw).release({})  # a fresh Isolation object = agent restarted
    assert ok is True and detail.startswith("released:")


def _cfg(port=1):
    cfg = dict(desk_agent.DEFAULTS)
    cfg["backend_ws"] = f"ws://127.0.0.1:{port}/ws/agent"
    cfg["modules"] = []
    return cfg


def test_g_release_via_fake_backend(fake_backend, tmp_path):
    agent = desk_agent.build_agent(_cfg(fake_backend.port), "test-token")
    agent.isolation.state_path = tmp_path / "state.json"
    agent.isolation.runner = FakeFirewall()
    agent._ping_period_s = 0.2
    agent._backoff = lambda n: 0.1
    t = threading.Thread(target=lambda: asyncio.run(agent.run()), daemon=True)
    t.start()
    try:
        hello = fake_backend.wait_for(lambda m: m.get("kind") == "hello", 3)
        assert hello is not None and "release" in hello["capabilities"]
        deadline = time.monotonic() + 3
        while "DESK-01" not in fake_backend.connected_hosts():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        cmd_id = fake_backend.send_cmd("DESK-01", "release", {})
        res = fake_backend.wait_for(lambda m: m.get("kind") == "cmd_result" and m.get("cmd_id") == cmd_id, 3)
        assert res["ok"] is True and res["detail"] == "not isolated (nothing to release)"
    finally:
        agent.stop()
        t.join(5)
