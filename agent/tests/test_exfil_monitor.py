import os
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import desk_agent  # noqa: E402
import exfil_monitor  # noqa: E402
from allowlist import Allowlist  # noqa: E402
from exfil_monitor import Conn, ExfilMonitor, ProcSample  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CFG = {"min_rate_bps": 2_000_000, "sustain_s": 3, "sample_s": 1.0}
ATTACKER = "192.168.43.23"
SOC = "192.168.43.10"
MB = 1_000_000


class FakeSources:
    def __init__(self):
        self.sent = 0
        self.procs: dict[int, ProcSample] = {}
        self.conns: list[Conn] = []

    def bytes_sent(self):
        return self.sent

    def processes(self, pids=None):
        self.asked = pids
        return {pid: ProcSample(p.pid, p.name, p.exe, p.io_bytes) for pid, p in self.procs.items()}

    def connections(self):
        return list(self.conns)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Rig:
    def __init__(self, allow=(SOC + "/32",)):
        self.src, self.clock, self.events = FakeSources(), Clock(), []
        self.mon = ExfilMonitor("DESK-01", CFG, Allowlist([{"cidr": c} for c in allow]), self.events.append,
                                sources=self.src, clock=self.clock)
        self.mon.sample()  # baseline

    def proc(self, pid, name="python.exe", exe="C:\\Python\\python.exe"):
        self.src.procs[pid] = ProcSample(pid, name, exe, 0)

    def second(self, upload, per_pid=None):
        """Advance 1 s: host sent `upload` bytes; per_pid = {pid: io bytes this second}."""
        self.clock.t += 1
        self.src.sent += upload
        for pid, n in (per_pid or {}).items():
            self.src.procs[pid].io_bytes += n
        self.mon.sample()

    def spikes(self):
        return [e for e in self.events if e["type"] == "net.upload_spike"]


def test_a_low_rate_nothing():
    rig = Rig()
    rig.proc(4242)
    rig.src.conns = [Conn(4242, ATTACKER, 9000)]
    for _ in range(5):
        rig.second(100_000, {4242: 100_000})
    assert rig.events == []


def test_b_sustained_spike_emits_once_at_fourth_sample():
    rig = Rig()
    rig.proc(4242)
    rig.src.conns = [Conn(4242, ATTACKER, 9000)]
    for i in range(3):
        rig.second(5 * MB, {4242: 5 * MB})
        assert rig.events == [], f"emitted too early at sample {i + 1}"
    rig.second(5 * MB, {4242: 5 * MB})
    assert len(rig.spikes()) == 1
    ev = rig.spikes()[0]
    assert ev["severity"] == "medium"
    assert ev["title"] == f"Upload spike from python.exe to {ATTACKER}:9000"
    d = ev["data"]
    assert d["pid"] == 4242 and d["process"] == "python.exe" and d["exe"] == "C:\\Python\\python.exe"
    assert d["remote_ip"] == ATTACKER and d["remote_port"] == 9000 and d["allowlisted"] is False
    assert abs(d["bytes_total"] - 20 * MB) <= 5 * MB
    assert d["rate_bps"] >= 2_000_000


def test_c_short_burst_then_timer_restarts():
    rig = Rig()
    rig.proc(4242)
    rig.src.conns = [Conn(4242, ATTACKER, 9000)]
    rig.second(5 * MB)
    rig.second(5 * MB)
    rig.second(10_000)
    assert rig.events == []
    for _ in range(3):
        rig.second(5 * MB)
    assert rig.events == []  # only 3 samples above since the restart
    rig.second(5 * MB)
    assert len(rig.spikes()) == 1
    assert abs(rig.spikes()[0]["data"]["bytes_total"] - 20 * MB) <= 5 * MB


def test_d_allowlisted_destination_silent(caplog):
    rig = Rig()
    rig.proc(4242)
    rig.src.conns = [Conn(4242, SOC, 8000)]
    with caplog.at_level("INFO", logger="agent.exfil"):
        for _ in range(8):
            rig.second(5 * MB, {4242: 5 * MB})
    assert rig.events == []
    assert "destination allowlisted" in caplog.text


def test_e_highest_proc_rate_wins():
    rig = Rig()
    rig.proc(100, name="chrome.exe")
    rig.proc(4242)
    rig.src.conns = [Conn(100, "192.168.43.50", 443), Conn(4242, ATTACKER, 9000)]
    for _ in range(4):
        rig.second(5 * MB, {100: 10_000, 4242: 5 * MB})
    assert [e["data"]["pid"] for e in rig.spikes()] == [4242]
    assert rig.spikes()[0]["data"]["rate_bps"] == 5 * MB


def test_f_zero_counters_lowest_pid_fallback():
    rig = Rig()
    rig.proc(300)
    rig.proc(200, name="evil.exe")
    rig.proc(100, name="backup.exe")
    rig.src.conns = [Conn(300, ATTACKER, 9000), Conn(200, ATTACKER, 9001), Conn(100, SOC, 8000)]
    for _ in range(4):
        rig.second(5 * MB)
    ev = rig.spikes()[0]
    assert ev["data"]["pid"] == 200 and ev["data"]["process"] == "evil.exe"
    assert ev["data"]["rate_bps"] == 5 * MB  # host rate when the process counter shows nothing


def test_g_throttle_same_pid():
    rig = Rig()
    rig.proc(4242)
    rig.src.conns = [Conn(4242, ATTACKER, 9000)]
    for _ in range(4):
        rig.second(5 * MB, {4242: 5 * MB})
    assert len(rig.spikes()) == 1
    for _ in range(9):
        rig.second(5 * MB, {4242: 5 * MB})
    assert len(rig.spikes()) == 1
    rig.second(5 * MB, {4242: 5 * MB})
    assert len(rig.spikes()) == 2


def test_h_new_pid_during_spike_immediate():
    rig = Rig()
    rig.proc(4242)
    rig.src.conns = [Conn(4242, ATTACKER, 9000)]
    for _ in range(4):
        rig.second(5 * MB, {4242: 5 * MB})
    rig.proc(5555, name="second.exe")
    rig.second(5 * MB, {4242: 5 * MB})  # 5555 has a baseline now
    rig.src.conns.append(Conn(5555, ATTACKER, 9002))
    rig.second(9 * MB, {4242: 1 * MB, 5555: 8 * MB})
    assert [e["data"]["pid"] for e in rig.spikes()] == [4242, 5555]


def test_i_allowlist_cidr():
    al = Allowlist([{"name": "SOC", "cidr": "192.168.43.10/32"}])
    assert al.is_allowed("192.168.43.10")
    assert not al.is_allowed("192.168.43.11")
    assert not al.is_allowed("not an ip")
    assert al.is_allowed("::ffff:192.168.43.10")


def test_i_allowlist_wildcard_domain_fake_resolver():
    asked = []

    def resolver(name, port):
        asked.append(name)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("13.107.4.50", 0)),
                (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2620:1ec:c11::200", 0, 0, 0))]

    al = Allowlist([{"name": "MS", "domains": ["*.microsoft.com"]}], resolver=resolver)
    assert asked == ["microsoft.com"]
    assert al.is_allowed("13.107.4.50") and al.is_allowed("2620:1ec:c11::200")
    assert not al.is_allowed("13.107.4.51")


def test_i_allowlist_resolver_errors_tolerated():
    def boom(name, port):
        raise socket.gaierror("offline")

    al = Allowlist([{"domains": ["*.windowsupdate.com"]}, {"cidr": "10.0.0.0/8"}, {"cidr": "bogus"}, "junk"],
                   resolver=boom)
    assert al.is_allowed("10.1.2.3")
    assert not al.is_allowed("192.168.43.23")


def test_i_from_file_real_yaml():
    seen = []
    al = Allowlist.from_file(REPO / "config" / "allowlist.yaml", resolver=lambda n, p: seen.append(n) or [])
    assert al.is_allowed("192.168.43.10")
    assert seen == ["windowsupdate.com", "microsoft.com"]
    import yaml

    data = yaml.safe_load((REPO / "config" / "allowlist.yaml").read_text(encoding="utf-8"))
    assert len(data["upload_allowlist"]) == 2


def test_i_from_file_missing(tmp_path, caplog):
    with caplog.at_level("WARNING"):
        al = Allowlist.from_file(tmp_path / "nope.yaml")
    assert al.networks == [] and "missing" in caplog.text


def test_j_psutil_sources_smoke():
    src = exfil_monitor.PsutilSources()
    assert isinstance(src.bytes_sent(), int)
    assert isinstance(src.connections(), list)
    only_me = src.processes({os.getpid(), 4_000_000})
    assert set(only_me) <= {os.getpid()}


def test_monitor_samples_only_connected_pids():
    rig = Rig()
    rig.proc(4242)
    rig.proc(7)
    rig.src.conns = [Conn(4242, ATTACKER, 9000)]
    rig.second(10)
    assert rig.src.asked == {4242}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_j_windows_processes_include_self():
    procs = exfil_monitor.PsutilSources().processes()
    assert os.getpid() in procs and procs[os.getpid()].io_bytes >= 0


def test_exfil_ticker_registered(monkeypatch):
    monkeypatch.setattr(desk_agent.Allowlist, "from_file", classmethod(lambda cls, *a, **k: cls([])))
    cfg = dict(desk_agent.DEFAULTS)
    cfg["modules"] = []
    agent = desk_agent.build_agent(cfg, "t")
    assert agent._tickers["exfil"][1] == 1.0
