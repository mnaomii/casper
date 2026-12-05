import io
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.eval.label_session import KEYMAP, labels_path_for, labels_path_from_raw, run  # noqa: E402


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
                      "5": "count0", "6": "count1", "7": "count2plus", "s": "still_on", "d": "still_off"}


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
