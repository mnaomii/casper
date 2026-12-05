import asyncio
import json
from pathlib import Path

import yaml

from bvl.ingest.pipeline import IngestPipeline
from bvl.ingest.replay_source import ReplaySource
from bvl.sensing import SensingEngine

ROOM = Path(__file__).resolve().parents[2] / "config" / "room.yaml"
HB = "HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0"


class FakeSensing:
    def __init__(self):
        self.flags = []

    def on_record(self, rec, ts):
        pass

    def set_replay(self, flag):
        self.flags.append(flag)


def real_engine(tmp_path):
    with ROOM.open(encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    return SensingEngine(cfg, lambda ev: None, calibration_path=tmp_path / "cal.json")


def test_fake_flags():
    s = FakeSensing()
    p = IngestPipeline(s, lambda ev: None)
    p.feed_line(1.0, "replay", HB, origin="replay")
    p.feed_line(2.0, "COM5", HB)
    p.feed_replay_line(3.0, "replay", HB)
    assert s.flags == [True, False, True]


def test_real_engine_state(tmp_path):
    eng = real_engine(tmp_path)
    p = IngestPipeline(eng, lambda ev: None)
    p.feed_line(1.0, "replay", HB, origin="replay")
    assert eng.state_fragment()["sensing"] == "replay"
    p.feed_line(2.0, "COM5", HB)
    assert eng.state_fragment()["sensing"] == "uncalibrated"


def test_feed_lines_replay(tmp_path):
    eng = real_engine(tmp_path)
    p = IngestPipeline(eng, lambda ev: None)
    assert p.feed_lines([HB, "junk"], origin="replay") == 1
    assert eng.state_fragment()["sensing"] == "replay"


def test_replay_source_end_to_end(tmp_path):
    eng = real_engine(tmp_path)
    p = IngestPipeline(eng, lambda ev: None)
    rec = tmp_path / "r.jsonl"
    rec.write_text("\n".join(json.dumps({"t": 10.0 + i, "port": "COM5", "line": HB}) for i in range(3)) + "\n",
                   encoding="utf-8")
    n = asyncio.run(ReplaySource(rec, p.feed_replay_line, speed=0).run())
    assert n == 3
    assert eng.state_fragment()["sensing"] == "replay"      # stays until a live line arrives
    assert p.counts["hb"] == 3


def test_replay_not_recorded(tmp_path):
    p = IngestPipeline(FakeSensing(), lambda ev: None)
    p.recordings_dir = tmp_path
    p.calibration_path = tmp_path / "none.json"
    path = Path(p.record("start", "x"))
    p.feed_replay_line(1.0, "replay", HB)
    p.record("stop")
    assert path.read_text(encoding="utf-8") == ""


def test_set_mode_replay(tmp_path):
    eng = real_engine(tmp_path)
    p = IngestPipeline(eng, lambda ev: None)
    rec = tmp_path / "r.jsonl"
    rec.write_text(json.dumps({"t": 0.0, "port": "COM5", "line": HB}) + "\n", encoding="utf-8")

    async def run():
        await p.set_mode("replay", str(rec))
        assert eng.state_fragment()["sensing"] == "replay"
        await asyncio.sleep(0.05)
        await p.set_mode("live")

    asyncio.run(run())
    assert p.counts["hb"] == 1
