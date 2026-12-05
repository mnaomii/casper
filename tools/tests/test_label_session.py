import io
import json
import pytest
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.eval.label_session import (  # noqa: E402
    KEYMAP, labels_path_for, labels_path_from_raw, main, run, run_unattended)


def fake_clock(start=1000.0, step=1.5):
    t = [start - step]

    def clock():
        t[0] += step
        return t[0]
    return clock


def test_run_writes_known_keys(tmp_path):
    path = tmp_path / "s-120000.labels.jsonl"
    seen = []
    counts = run(iter(["2", "3", "i", "x", "q", "4"]), fake_clock(), path, on_label=seen.append, out=io.StringIO())
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [x["label"] for x in lines] == ["desk", "workbench", "in"]
    assert [x["t"] for x in lines] == [1000.0, 1001.5, 1003.0]
    assert counts == {"desk": 1, "workbench": 1, "in": 1}
    assert seen == lines


def test_file_name_pattern(tmp_path):
    p = labels_path_for(tmp_path, "s2-desk", clock=lambda: 1_700_000_000.0)
    assert p.parent == tmp_path
    assert re.fullmatch(r"s2-desk-\d{6}\.labels\.jsonl", p.name)
    assert labels_path_from_raw(tmp_path / "s2-desk-101500.jsonl") == tmp_path / "s2-desk-101500.labels.jsonl"


def test_keymap():
    assert KEYMAP == {"1": "door", "2": "desk", "3": "workbench", "4": "rack", "0": "empty", "i": "in", "o": "out",
                      "t": "tailgate", "f": "foil_on", "r": "foil_off",
                      "5": "count0", "6": "count1", "7": "count2plus", "s": "still_on", "d": "still_off", "b": "badge"}


def test_point_event_keys_write_labels(tmp_path):
    path = tmp_path / "s-120000.labels.jsonl"
    counts = run(iter(["t", "f", "r", "T", "q"]), fake_clock(), path, out=io.StringIO())
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [x["label"] for x in lines] == ["tailgate", "foil_on", "foil_off", "tailgate"]
    assert [x["t"] for x in lines] == [1000.0, 1001.5, 1003.0, 1004.5]
    assert counts == {"tailgate": 2, "foil_on": 1, "foil_off": 1}


def test_point_event_help_lists_keys():
    script = pathlib.Path(__file__).resolve().parents[1] / "eval" / "label_session.py"
    doc = script.read_text(encoding="utf-8")
    for key in ("t tailgate", "f foil on", "r foil removed"):
        assert key in doc


def test_help_exits_zero():
    script = pathlib.Path(__file__).resolve().parents[1] / "eval" / "label_session.py"
    res = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert res.returncode == 0
    assert "--scenario" in res.stdout


def test_count_and_still_keys_write_labels(tmp_path):
    path = tmp_path / "ml-two-a-120000.labels.jsonl"
    counts = run(iter(["6", "2", "s", "7", "d", "5", "q"]), fake_clock(), path, out=io.StringIO())
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [x["label"] for x in lines] == ["count1", "desk", "still_on", "count2plus", "still_off", "count0"]
    assert counts == {"count1": 1, "desk": 1, "still_on": 1, "count2plus": 1, "still_off": 1, "count0": 1}


def test_count_and_still_help_lists_keys():
    script = pathlib.Path(__file__).resolve().parents[1] / "eval" / "label_session.py"
    doc = script.read_text(encoding="utf-8")
    for key in ("5 count0", "6 count1", "7 count2plus", "s still on", "d still off"):
        assert key in doc


def test_badge_key_writes_label(tmp_path):
    path = tmp_path / "s-120000.labels.jsonl"
    counts = run(iter(["b", "i", "B", "q"]), fake_clock(), path, out=io.StringIO())
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [x["label"] for x in lines] == ["badge", "in", "badge"]
    assert counts == {"badge": 2, "in": 1}


class FakeRec:
    made: list = []

    def __init__(self, directory):
        self.directory = directory
        self.path = pathlib.Path(directory) / f"ov-{len(FakeRec.made):06d}.jsonl"
        self.started = self.stopped = False
        FakeRec.made.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True
        return 0


def test_unattended_rotates_and_exits(tmp_path):
    FakeRec.made = []
    now = [0.0]

    def sleep(s):
        now[0] += s

    files = run_unattended("0", 2.5, lambda: FakeRec(tmp_path), tmp_path, "ov", 3600.0,
                           clock=lambda: now[0], sleep=sleep, out=io.StringIO())
    assert len(files) == 3 and now[0] == 2.5 * 3600
    assert all(r.started and r.stopped for r in FakeRec.made)
    for f in files:
        lines = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
        assert [x["label"] for x in lines] == ["empty"]


def test_unattended_no_record(tmp_path):
    now = [1_700_000_000.0]
    files = run_unattended("0", 1, None, tmp_path, "ov", 1800.0, clock=lambda: now[0],
                           sleep=lambda s: now.__setitem__(0, now[0] + s), out=io.StringIO())
    assert len(files) == 2


def test_unattended_label_zero_is_empty_count0(tmp_path):
    from tools.ml import build_dataset as bd
    now = [0.0]
    files = run_unattended("0", 1, None, tmp_path, "ov", 1800.0, clock=lambda: now[0],
                           sleep=lambda s: now.__setitem__(0, now[0] + s), out=io.StringIO())
    for f in files:
        states = bd.label_states(bd.load_jsonl(f))
        assert states[-1][1]["zone"] == "empty" and states[-1][1]["count"] == 0


def test_unattended_rejects_point_event_key(tmp_path):
    with pytest.raises(ValueError):
        run_unattended("b", 1, None, tmp_path, "ov", 60.0, clock=lambda: 0.0, sleep=lambda s: None)


def test_main_label_validation(capsys):
    assert main(["--scenario", "x", "--unattended", "--label", "b", "--no-record"]) == 2
    assert main(["--scenario", "x", "--unattended", "--label", "z", "--no-record"]) == 2
    assert "--label" in capsys.readouterr().err
