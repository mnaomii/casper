import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import desk_agent  # noqa: E402
import isolation  # noqa: E402
from test_release import FakeFirewall  # noqa: E402

AGENT = Path(__file__).resolve().parents[1]
SOC = "192.168.43.10"
T0 = 1_765_011_234.5


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def make(tmp_path, fw, clock):
    return isolation.Isolation(SOC, state_path=tmp_path / "state.json", runner=fw, probe=lambda ip, port: True,
                               clock=clock, host="DESK-01")


def _isolated(tmp_path, fw, clock):
    iso = make(tmp_path, fw, clock)
    assert iso.isolate({})[0]
    return iso


def test_no_release_before_failsafe(tmp_path):
    fw, clock, events = FakeFirewall(), Clock(), []
    iso = _isolated(tmp_path, fw, clock)
    n = len(fw.scripts)
    clock.t += 9 * 60
    iso.failsafe_tick(10, events.append)
    assert events == [] and len(fw.scripts) == n
    assert iso.is_isolated()


def test_release_after_failsafe(tmp_path, caplog):
    fw, clock, events = FakeFirewall(), Clock(), []
    iso = _isolated(tmp_path, fw, clock)
    n = len(fw.scripts)
    clock.t += 10.1 * 60
    with caplog.at_level("WARNING"):
        iso.failsafe_tick(10, events.append)
    assert "FAILSAFE: isolation older than 10 min, releasing" in caplog.text
    assert any(s.startswith("$ErrorActionPreference='Continue'") and "Set-NetFirewallProfile" in s
               for s in fw.scripts[n:])
    assert len(events) == 1
    ev = events[0]
    assert ev["type"] == "response.release" and ev["severity"] == "info" and ev["layer"] == "response"
    assert ev["title"] == "Failsafe released DESK-01 after 10 min"
    d = ev["data"]
    assert d["by"] == "failsafe" and d["cmd_id"] is None and d["csf"] == ["RC.RP"]
    assert d["ok"] is True and d["host"] == "DESK-01" and d["detail"].startswith("released:")
    assert not iso.is_isolated()
    iso.failsafe_tick(10, events.append)  # released: nothing more
    assert len(events) == 1


def test_not_isolated_nothing(tmp_path):
    fw, events = FakeFirewall(), []
    make(tmp_path, fw, Clock()).failsafe_tick(10, events.append)
    assert events == [] and fw.scripts == []


def test_failsafe_after_restart(tmp_path):
    fw, clock, events = FakeFirewall(), Clock(), []
    _isolated(tmp_path, fw, clock)
    clock.t += 11 * 60
    fresh = make(tmp_path, fw, clock)  # agent restarted: new object, same state.json
    fresh.failsafe_tick(10, events.append)
    assert len(events) == 1 and events[0]["data"]["ok"] is True
    assert "isolated_at" not in json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))


def test_failed_release_reports_medium_and_backs_off(tmp_path):
    fw, clock, events = FakeFirewall(apply_restore=False), Clock(), []
    iso = _isolated(tmp_path, fw, clock)
    clock.t += 11 * 60
    iso.failsafe_tick(10, events.append)
    assert len(events) == 1
    assert events[0]["severity"] == "medium" and events[0]["data"]["ok"] is False
    clock.t += 1
    iso.failsafe_tick(10, events.append)  # no retry every second
    assert len(events) == 1
    clock.t += isolation.FAILSAFE_RETRY_S
    iso.failsafe_tick(10, events.append)
    assert len(events) == 2


def test_failsafe_ticker_registered():
    cfg = dict(desk_agent.DEFAULTS)
    cfg["modules"] = []
    agent = desk_agent.build_agent(cfg, "t")
    assert "failsafe" in agent._tickers
    assert agent._tickers["failsafe"][1] == 1.0
    assert agent.isolation.host == cfg["host"]


def test_release_ps1_static():
    raw = (AGENT / "release.ps1").read_bytes()
    assert all(b < 128 for b in raw), "release.ps1 must be ASCII only"
    text = raw.decode("ascii")
    for needle in ("Remove-NetFirewallRule -Group 'BVL'", "*_release.ps1", "state.json", "firewall_profiles",
                   "UTF8Encoding $false", "IsInRole", "isolated_at", "Sort-Object Name", "try {", "catch {",
                   "ERROR: run this in an elevated PowerShell (Run as administrator)",
                   "no saved state: applied defaults (Allow)", "removed BVL firewall rules"):
        assert needle in text, needle
    # rules removed only after the profiles were restored
    assert text.index("Set-NetFirewallProfile -Profile $name") < text.index("Remove-NetFirewallRule -Group 'BVL'")
