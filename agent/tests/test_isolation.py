import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
import isolation  # noqa: E402

SOC = "192.168.43.10"
PROFILES_JSON = json.dumps([
    {"Name": "Domain", "Enabled": "True", "DefaultOutboundAction": "NotConfigured"},
    {"Name": "Private", "Enabled": "True", "DefaultOutboundAction": "Allow"},
    {"Name": "Public", "Enabled": "False", "DefaultOutboundAction": "Allow"},
])


class FakeRunner:
    """Records scripts; answers the read-state call with `state_out`, the rest with `change_rc`."""

    def __init__(self, state_out=PROFILES_JSON, state_rc=0, change_rc=0, change_err="", on_call=None):
        self.scripts = []
        self.state_out, self.state_rc = state_out, state_rc
        self.change_rc, self.change_err = change_rc, change_err
        self.on_call = on_call

    def __call__(self, script, timeout=20.0):
        self.scripts.append(script)
        if self.on_call:
            self.on_call(len(self.scripts), script)
        if script.startswith("Get-NetFirewallProfile"):
            return self.state_rc, self.state_out, "" if self.state_rc == 0 else "Access is denied.\r\nmore"
        if "New-NetFirewallRule" in script:
            return self.change_rc, "", self.change_err
        return 0, "", ""  # rollback / restore


def make(tmp_path, runner, probe=lambda ip, port: True, soc=SOC):
    return isolation.Isolation(soc, state_path=tmp_path / "state.json", runner=runner, probe=probe,
                               clock=lambda: 1765011234.5)


def test_a_happy_path_order_and_state_saved_first(tmp_path):
    seen_state = {}

    def on_call(n, script):
        if n == 2:
            seen_state.update(json.loads((tmp_path / "state.json").read_text(encoding="utf-8")))

    runner = FakeRunner(on_call=on_call)
    iso = make(tmp_path, runner)
    ok, detail = iso.isolate({})
    assert ok is True
    assert detail == "isolated: SOC reachable=True, internet reachable=True (probe 1.1.1.1:443)"
    assert len(runner.scripts) == 2
    assert runner.scripts[0].startswith("Get-NetFirewallProfile")
    change = runner.scripts[1]
    assert change.index("New-NetFirewallRule -DisplayName 'BVL-allow-soc'") < change.index("-DefaultOutboundAction Block")
    assert change.index("-Enabled True") < change.index("New-NetFirewallRule")
    assert f"-RemoteAddress {SOC}" in change
    assert seen_state["isolated_at"] == 1765011234.5
    assert seen_state["firewall_profiles"] == json.loads(PROFILES_JSON)
    assert iso.is_isolated()


def test_a_probe_ip_arg_used(tmp_path):
    probes = []
    iso = make(tmp_path, FakeRunner(), probe=lambda ip, port: probes.append((ip, port)) or ip == SOC)
    ok, detail = iso.isolate({"probe_ip": "192.168.43.23"})
    assert ok is True
    assert probes == [(SOC, 8000), ("192.168.43.23", 443)]
    assert detail.endswith("internet reachable=False (probe 192.168.43.23:443)")


def test_invalid_probe_ip_changes_nothing(tmp_path):
    runner = FakeRunner()
    iso = make(tmp_path, runner)
    assert iso.isolate({"probe_ip": "1.1.1.1; Remove-Item C:\\"}) == (False, "invalid probe_ip")
    assert runner.scripts == []


def test_b_already_isolated_no_resave(tmp_path):
    runner = FakeRunner()
    iso = make(tmp_path, runner)
    assert iso.isolate({})[0]
    before = (tmp_path / "state.json").read_text(encoding="utf-8")
    ok, detail = iso.isolate({})
    assert ok is True and detail.startswith("already isolated since ")
    assert len(runner.scripts) == 2
    assert (tmp_path / "state.json").read_text(encoding="utf-8") == before


def test_c_invalid_state_no_change(tmp_path):
    bad = json.dumps([{"Name": "Domain", "Enabled": "True", "DefaultOutboundAction": "Weird"}])
    runner = FakeRunner(state_out=bad)
    iso = make(tmp_path, runner)
    ok, detail = iso.isolate({})
    assert ok is False and detail.startswith("cannot read firewall state")
    assert len(runner.scripts) == 1
    assert not iso.is_isolated()


@pytest.mark.parametrize("out", ["not json", "[]", "[1]", json.dumps([{"Name": "Evil", "Enabled": "True",
                                                                       "DefaultOutboundAction": "Allow"}])])
def test_c_other_bad_outputs(tmp_path, out):
    runner = FakeRunner(state_out=out)
    assert make(tmp_path, runner).isolate({})[0] is False
    assert len(runner.scripts) == 1


def test_c_read_rc_nonzero_first_stderr_line(tmp_path):
    iso = make(tmp_path, FakeRunner(state_rc=1, state_out=""))
    assert iso.isolate({}) == (False, "cannot read firewall state: Access is denied.")


def test_d_change_fails_rolls_back(tmp_path):
    runner = FakeRunner(change_rc=1, change_err="Set-NetFirewallProfile : Access is denied.\nat line 2")
    iso = make(tmp_path, runner)
    ok, detail = iso.isolate({})
    assert ok is False
    assert detail == "isolate failed: Set-NetFirewallProfile : Access is denied.; rolled back"
    restore = runner.scripts[2]
    assert "Set-NetFirewallProfile -Profile Domain -Enabled True -DefaultOutboundAction NotConfigured" in restore
    assert "Set-NetFirewallProfile -Profile Public -Enabled False -DefaultOutboundAction Allow" in restore
    assert restore.rstrip().endswith("Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue")
    assert not iso.is_isolated()


def test_e_soc_unreachable_rolls_back(tmp_path):
    runner = FakeRunner()
    iso = make(tmp_path, runner, probe=lambda ip, port: False)
    ok, detail = iso.isolate({})
    assert ok is False
    assert detail == f"isolation rolled back: SOC {SOC}:8000 unreachable after the change"
    assert len(runner.scripts) == 3 and "Remove-NetFirewallRule -Group 'BVL'" in runner.scripts[2]
    assert not iso.is_isolated()


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_f_no_powershell_off_windows(tmp_path):
    assert isolation.run_ps("Get-NetFirewallProfile") == (127, "", "powershell not available")
    iso = isolation.Isolation(SOC, state_path=tmp_path / "state.json")
    ok, detail = iso.isolate({})
    assert ok is False and detail.startswith("cannot read firewall state")
    assert not (tmp_path / "state.json").exists()


def test_f_runner_127(tmp_path):
    runner = FakeRunner(state_rc=127, state_out="")
    assert make(tmp_path, runner).isolate({})[0] is False


def test_g_single_object_json(tmp_path):
    one = json.dumps({"Name": "Public", "Enabled": "True", "DefaultOutboundAction": "Allow"})
    iso = make(tmp_path, FakeRunner(state_out=one))
    assert iso.isolate({})[0] is True
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert state["firewall_profiles"] == [json.loads(one)]


@pytest.mark.parametrize("soc", ["192.168.43.10; Remove-Item x", "", "soc.local", "::1", "1.2.3.4/24", None])
def test_h_hostile_soc_ip(tmp_path, soc):
    with pytest.raises(ValueError):
        isolation.Isolation(soc, state_path=tmp_path / "state.json")


def test_unknown_keys_preserved_and_bom_tolerated(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps({"usbstor_start_prev": 3}), encoding="utf-8-sig")
    iso = make(tmp_path, FakeRunner())
    assert iso.isolate({})[0] is True
    raw = (tmp_path / "state.json").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert json.loads(raw)["usbstor_start_prev"] == 3


def test_parse_profiles_rejects_duplicates():
    dup = json.dumps([{"Name": "Public", "Enabled": "True", "DefaultOutboundAction": "Allow"}] * 2)
    assert isolation.parse_profiles(dup) is None


def test_tcp_reachable_closed_port():
    assert isolation.tcp_reachable("127.0.0.1", 1, timeout=0.5) is False


def test_isolate_registered_in_agent():
    cfg = dict(desk_agent.DEFAULTS)
    cfg["modules"] = []
    agent = desk_agent.build_agent(cfg, "t")
    assert "isolate" in agent.capabilities()
    assert isinstance(agent.isolation, isolation.Isolation)
    assert agent.isolation.soc_ip == cfg["soc_ip"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_run_ps_read_only_on_windows():
    rc, out, err = isolation.run_ps("Get-NetFirewallProfile | Select -First 1 Name | ConvertTo-Json -Compress")
    assert rc == 0, err
    assert '"Name"' in out
