import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from bvl.ingest.pipeline import IngestPipeline
from bvl.ingest.recorder import RawRecorder, sidecar_path

CLOCK_TS = dt.datetime(2026, 12, 5, 12, 34, 56).timestamp()


def clock():
    return CLOCK_TS


def test_file_name_and_lines(tmp_path):
    rec = RawRecorder(tmp_path, clock=clock, calibration_path=tmp_path / "none.json")
    path = rec.start("normal")
    assert re.match(r"^normal-\d{6}\.jsonl$", path.name)
    assert path.name == "normal-123456.jsonl"
    assert rec.is_recording
    for i in range(3):
        rec.write(100.0 + i, "COM5", f"LOG,0,I,{i}")
    assert rec.stop() == 3
    assert not rec.is_recording
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 3
    assert all(set(r) == {"t", "port", "line"} for r in rows)
    assert rows[1] == {"t": 101.0, "port": "COM5", "line": "LOG,0,I,1"}


def test_bad_scenario(tmp_path):
    rec = RawRecorder(tmp_path, clock=clock)
    with pytest.raises(ValueError):
        rec.start("A b")


def test_write_before_start(tmp_path):
    rec = RawRecorder(tmp_path, clock=clock)
    rec.write(1.0, "COM5", "x")
    assert rec.stop() == 0
    assert list(tmp_path.iterdir()) == []


def test_sidecar(tmp_path):
    cal = tmp_path / "cal.json"
    cal.write_text('{"version": 1}', encoding="utf-8")
    rec = RawRecorder(tmp_path / "rec", clock=clock, calibration_path=cal)
    path = rec.start("normal")
    assert sidecar_path(path).read_text(encoding="utf-8") == '{"version": 1}'
    rec.stop()
    rec2 = RawRecorder(tmp_path / "rec2", clock=clock, calibration_path=tmp_path / "missing.json")
    path2 = rec2.start("normal")
    assert not sidecar_path(path2).exists()
    rec2.stop()


def test_pipeline_records_junk_and_skips_replay(tmp_path):
    p = IngestPipeline(None, lambda ev: None)
    p.recordings_dir = tmp_path
    p.calibration_path = tmp_path / "none.json"
    path = Path(p.record("start", "s1-normal"))
    p.feed_line(1.0, "COM5", "rst:0x1 junk")
    p.feed_line(2.0, "COM5", "HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0")
    p.feed_line(3.0, "COM5", "LOG,1,I,replayed", origin="replay")
    assert p.record("stop") == str(path)
    assert p.recorder is None
    lines = [json.loads(x)["line"] for x in path.read_text(encoding="utf-8").splitlines()]
    assert lines == ["rst:0x1 junk", "HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0"]
    assert p.record("stop") is None


def test_record_raw_help():
    tool = Path(__file__).resolve().parents[2] / "tools" / "record_raw.py"
    res = subprocess.run([sys.executable, str(tool), "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "--scenario" in res.stdout
