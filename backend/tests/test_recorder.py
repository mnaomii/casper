import json
import logging

from bvl.core.recorder import Recorder

DAY = 86400


def test_write_flush_roundtrip(tmp_path):
    r = Recorder(tmp_path / "new" / "data")  # missing dir is created
    evs = [{"id": str(i), "ts": 1_700_000_000.0, "title": "é"} for i in range(3)]
    for e in evs:
        r.write(e)
    r.flush()
    lines = r.path_for(1_700_000_000.0).read_text(encoding="utf-8").splitlines()
    assert [json.loads(x) for x in lines] == evs


def test_two_dates_two_files(tmp_path):
    r = Recorder(tmp_path)
    r.write({"ts": 1_700_000_000.0})
    r.write({"ts": 1_700_000_000.0 + DAY})
    r.flush()
    assert len(list(tmp_path.glob("events-*.jsonl"))) == 2


def test_write_after_close_ok(tmp_path):
    r = Recorder(tmp_path)
    r.write({"ts": 1.0})
    r.close()
    r.write({"ts": 2.0})
    r.flush()
    assert len(r.path_for(1.0).read_text().splitlines()) == 1


def test_unwritable_logs(tmp_path, caplog):
    blocker = tmp_path / "f"
    blocker.write_text("x")
    with caplog.at_level(logging.ERROR, logger="bvl"):
        r = Recorder(blocker / "sub")  # parent is a file
        r.write({"ts": 1.0})
        r.flush()
    assert "recorder" in caplog.text
