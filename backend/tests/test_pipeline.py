import logging
import sys

import pytest

from bvl.ingest import pipeline as pl
from bvl.ingest.parser import BadgeRecord, CsiRecord, HbRecord, MgmtRecord, MgmtSumRecord, MmwRecord
from bvl.ingest.pipeline import IngestPipeline

CSI = "CSI,1,0,1234,-45,-92,11,1,0,0,11,5000123,0,8,0102030405060708"
HB = "HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0"
BADGE = "BADGE,0,123456,04A1B2C3"
MGMT = "MGMT,1,123456,DEAUTH,-60,aa:bb:cc:dd:ee:ff,11:22:33:44:55:66,11:22:33:44:55:66,7"
MGMTSUM = "MGMTSUM,1,123456,12,0,3"
MMW = "MMW,0,123456,2,0,0,85,40"
LOG = "LOG,2,W,ACK CH 11"


class FakeSensing:
    def __init__(self):
        self.calls = []
        self.ports = []

    def on_record(self, rec, ts):
        self.calls.append((rec, ts))

    def set_node_port(self, node, port):
        self.ports.append((node, port))


class Hooks:
    def __init__(self):
        self.badge, self.mgmt, self.mgmtsum = [], [], []

    def kwargs(self):
        return {
            "badge_hook": lambda rec, emit: self.badge.append((rec, emit)),
            "mgmt_hook": lambda rec, emit: self.mgmt.append((rec, emit)),
            "mgmtsum_hook": lambda rec, emit: self.mgmtsum.append((rec, emit)),
        }


def _emit(ev):
    pass


@pytest.fixture
def rig():
    sensing, hooks = FakeSensing(), Hooks()
    return sensing, hooks, IngestPipeline(sensing, _emit, **hooks.kwargs())


def test_sensing_records(rig):
    sensing, hooks, p = rig
    p.feed_line(10.0, "COM5", CSI)
    p.feed_line(11.0, "COM6", HB)
    p.feed_line(12.0, "COM7", MMW)
    kinds = [(type(r), ts) for r, ts in sensing.calls]
    assert kinds == [(CsiRecord, 10.0), (HbRecord, 11.0), (MmwRecord, 12.0)]
    assert hooks.badge == hooks.mgmt == hooks.mgmtsum == []


def test_hooks(rig):
    sensing, hooks, p = rig
    p.feed_line(1.0, "COM5", BADGE)
    p.feed_line(1.0, "COM5", MGMT)
    p.feed_line(1.0, "COM5", MGMTSUM)
    assert len(hooks.badge) == 1 and isinstance(hooks.badge[0][0], BadgeRecord)
    assert hooks.badge[0][1] is _emit
    assert isinstance(hooks.mgmt[0][0], MgmtRecord) and hooks.mgmt[0][1] is _emit
    assert isinstance(hooks.mgmtsum[0][0], MgmtSumRecord)
    assert sensing.calls == []
    assert p.counts["badge"] == p.counts["mgmt"] == p.counts["mgmtsum"] == 1


def test_log(rig, caplog):
    _, _, p = rig
    with caplog.at_level(logging.INFO, logger="bvl.fw"):
        p.feed_line(1.0, "COM5", LOG)
    assert any("node 2: ACK CH 11" in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)
    assert p.recent_logs[-1].text == "ACK CH 11"


def test_junk(rig):
    _, _, p = rig
    for line in ["rst:0x1 (POWERON_RESET)", "", "CSI,1,0", "CSI,9,0,1,-45,-92,11,1,0,0,11,1,0,2,0102"]:
        assert p.feed_line(1.0, "COM5", line) is None
    assert p.counts["ignored"] == 4


def test_raising_hook_does_not_stop_ingest():
    sensing = FakeSensing()

    def boom(rec, emit):
        raise RuntimeError("hook bug")

    p = IngestPipeline(sensing, _emit, badge_hook=boom)
    p.feed_line(1.0, "COM5", BADGE)
    p.feed_line(2.0, "COM5", HB)
    assert len(sensing.calls) == 1


def test_raising_sensing_does_not_stop_ingest():
    class Bad(FakeSensing):
        def on_record(self, rec, ts):
            raise ValueError("engine bug")

    hooks = Hooks()
    p = IngestPipeline(Bad(), _emit, **hooks.kwargs())
    p.feed_line(1.0, "COM5", CSI)
    p.feed_line(1.0, "COM5", BADGE)
    assert len(hooks.badge) == 1


def test_port_nodes(rig):
    sensing, _, p = rig
    p.feed_line(1.0, "COM5", CSI)
    assert p.port_nodes["COM5"] == 1
    assert sensing.ports == [(1, "COM5")]
    p.feed_line(1.0, "COM5", CSI)
    assert sensing.ports == [(1, "COM5")]       # only on change


def test_missing_d_module_is_noop(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "bvl.rules.badge_vs_body", None)   # import fails
    p = IngestPipeline(FakeSensing(), _emit)
    with caplog.at_level(logging.WARNING, logger="bvl.ingest"):
        p.feed_line(1.0, "COM5", BADGE)
        p.feed_line(1.0, "COM5", BADGE)
    warnings = [r for r in caplog.records if "handle_badge_record" in r.getMessage()]
    assert len(warnings) == 1
    assert p.counts["badge"] == 2


def test_feed_lines(rig):
    sensing, _, p = rig
    assert p.feed_lines([HB, "junk"]) == 1
    assert p.feed_lines([HB, CSI], recv_ts=5.0, port="replay") == 2
    assert sensing.calls[-1][1] == 5.0
    assert p.port_nodes["replay"] == 1


def test_recorder_called_first(rig):
    _, _, p = rig
    seen = []

    class Rec:
        def write(self, ts, port, line):
            seen.append((ts, port, line))

    p.recorder = Rec()
    p.feed_line(3.0, "COM5", "junk")
    p.feed_line(4.0, "COM5", HB)
    assert seen == [(3.0, "COM5", "junk"), (4.0, "COM5", HB)]


def test_b_glue_call_order(rig):
    sensing, _, p = rig
    rec = p.feed_line(HB, 7.0, "live")
    assert isinstance(rec, HbRecord)
    assert sensing.calls[-1][1] == 7.0


def test_stale_hook_name_absent():
    import inspect
    assert "on_badge" + "_record" not in inspect.getsource(pl)
