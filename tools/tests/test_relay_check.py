import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.relay_check import Collector, listen_summary, run  # noqa: E402

from bvl.sensing.synth import synth_lines  # noqa: E402


class FakeRig:
    """Simulates the firmware: relay=True puts all 4 nodes on COM5 (node 0 re-emits 1..3)."""

    def __init__(self, relay=True, dead=(), rate_hz=20.0, drop_ch_ack=True):
        self.c = Collector()
        self.relay = relay
        self.dead = set(dead)
        self.rate_hz = rate_hz
        self.drop_ch_ack = drop_ch_ack
        self.listened = False
        self.sent = []
        self.t = 0.0

    def port(self, n):
        return "COM5" if self.relay else f"COM{n + 5}"

    def emit(self, n, line):
        if n not in self.dead:
            self.c(self.t, self.port(n), line)

    def wait(self, seconds):
        self.t += seconds
        if not self.listened:
            self.listened = True
            for _t, line in synth_lines([], seconds, rate_hz=self.rate_hz):
                self.emit(int(line.split(",")[1]), line)

    def run_cmd(self, n, cmd):
        word, _, arg = cmd.partition(" ")
        if word == "PING":
            self.emit(n, f"LOG,{n},I,PONG")
        elif word == "TO" and n == 0 and self.relay:
            target, _, inner = arg.partition(" ")
            self.emit(0, f"LOG,0,I,ACK TO {arg}")
            self.run_cmd(int(target), inner)
        elif word in ("RATE", "CH"):
            if n == 0 and self.relay:
                for m in (1, 2, 3):
                    self.run_cmd(m, cmd)
            if not (word == "CH" and n != 0 and self.drop_ch_ack):
                self.emit(n, f"LOG,{n},I,ACK {cmd}")

    def write(self, port, cmd):
        self.sent.append((port, cmd))
        n = 0 if self.relay else int(port[3:]) - 5
        self.run_cmd(n, cmd)
        return True


def test_relay_all_good():
    rig = FakeRig()
    ok, text = run(rig.c, rig.write, rig.wait, listen_s=5, min_rate=10, rate=20, channel=6)
    assert ok, text
    assert text.endswith("PASS")
    assert ("COM5", "PING") in rig.sent
    assert ("COM5", "TO 2 PING") in rig.sent
    assert ("COM5", "RATE 20") in rig.sent and ("COM5", "CH 6") in rig.sent
    assert len([s for s in rig.sent if s[1].startswith("RATE")]) == 1


def test_relay_dead_node_fails():
    rig = FakeRig(dead={3})
    ok, text = run(rig.c, rig.write, rig.wait, listen_s=5, min_rate=10)
    assert not ok
    assert "nothing heard from node 3" in text
    assert "node 3 did not answer `TO 3 PING`" in text


def test_usb_mode_pings_each_port():
    rig = FakeRig(relay=False, rate_hz=50.0)
    ok, text = run(rig.c, rig.write, rig.wait, listen_s=5, min_rate=40, rate=50)
    assert ok, text
    assert {("COM5", "PING"), ("COM6", "PING"), ("COM7", "PING"), ("COM8", "PING")} <= set(rig.sent)
    assert not any(cmd.startswith("TO") for _p, cmd in rig.sent)


def test_slow_link_fails():
    rig = FakeRig(rate_hz=5.0)
    ok, text = run(rig.c, rig.write, rig.wait, listen_s=5, min_rate=10)
    assert not ok
    assert "link 0->1" in text


def test_listen_summary_counts_relay_drop_and_channels():
    items = [(0.0, "COM5", "HB,0,1,1,1,1,1,1,11,esp32,0.1.0"),
             (0.1, "COM5", "HB,1,1,1,1,1,1,1,6,esp32,0.1.0"),
             (0.2, "COM5", "LOG,0,W,relay_drop nopeer=1 send=0 big=0 rxq=0 bad=0")]
    s = listen_summary(items, 1.0)
    assert s["relay_drop"] == 1
    assert s["nodes"][0]["channels"] == {11} and s["nodes"][1]["channels"] == {6}
    assert s["nodes"][1]["ports"] == {"COM5"}
