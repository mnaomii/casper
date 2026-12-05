import json
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.eval import evaluate as ev  # noqa: E402

from bvl.sensing.synth import SCENARIOS, synth_lines, write_jsonl  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
CFG = ev.load_config(ROOT / "backend" / "tests" / "fixtures" / "room_square.yaml")   # square layout the synthetic scenarios were written for
START = 2000.0
HEADINGS = ["## Zone accuracy", "## Door crossings", "## Latency", "## Blinding", "## Failures"]


def write_labels(path, labels):
    path.write_text("".join(json.dumps(x) + "\n" for x in labels), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("eval")
    empty = d / "empty-100000.jsonl"
    write_jsonl(synth_lines([], 40.0, start_ts=1000.0), empty)
    cal = ev.calibrate_offline(empty, CFG, d / "cal.json")
    for name in ("zone_desk", "in_out"):
        segments, duration = SCENARIOS[name]
        write_jsonl(synth_lines(segments, duration, start_ts=START, seed=3), d / f"{name}-100000.jsonl")
    return d, empty, cal


def run(d, cal, name, labels, settle=1.5):
    events, ticks = ev.run_offline(d / f"{name}-100000.jsonl", CFG, calibration_path=cal)
    return ev.evaluate_session(events, labels, ticks, settle)


def test_zone_desk_accuracy(files):
    d, _, cal = files
    res = run(d, cal, "zone_desk", [{"t": START + 5, "label": "desk"}, {"t": START + 25, "label": "empty"}])
    desk = [s for s in res["segments"] if s["label"] == "desk"]
    assert len(desk) == 1
    assert desk[0]["pred"] == "desk"
    assert res["zone_accuracy"] == 1.0, res["failures"]
    assert res["confusion"]["desk"]["desk"] == 1
    assert res["latency"]["zone"] and res["latency"]["zone"][0] >= 0


def test_in_out_recall(files):
    d, _, cal = files
    res = run(d, cal, "in_out", [{"t": START + 5.0, "label": "in"}, {"t": START + 15.0, "label": "out"}])
    assert res["door"]["in"]["recall"] == 1.0, res["failures"]
    assert res["door"]["out"]["recall"] == 1.0, res["failures"]


def test_new_point_event_labels_are_ignored(files):
    d, _, cal = files
    labels = [
        {"t": START + 5, "label": "desk"},
        {"t": START + 25, "label": "empty"},
        {"t": START + 6, "label": "tailgate"},
        {"t": START + 7, "label": "foil_on"},
        {"t": START + 8, "label": "foil_off"},
    ]
    res = run(d, cal, "zone_desk", labels)
    assert res["zone_accuracy"] == 1.0, res["failures"]
    assert set(res["door"]) == {"in", "out"}
    assert not any("tailgate" in f or "foil" in f for f in res["failures"])


def test_wrong_labels_fail_honestly(files, tmp_path):
    d, _, cal = files
    res = run(d, cal, "zone_desk", [{"t": START + 5, "label": "rack"}])
    assert res["zone_accuracy"] == 0.0
    assert res["confusion"]["rack"]["desk"] == 1
    assert any("`rack`" in f for f in res["failures"])
    out = ev.write_report([("zone_desk-100000.jsonl", res)], tmp_path / "eval-results.md", tmp_path / "chart.png")
    text = out.read_text(encoding="utf-8")
    assert text.startswith("# Evaluation results")
    for h in HEADINGS:
        assert h in text
    assert "labelled `rack`" in text


def test_evaluate_session_door_matching_unit():
    events = [(10.5, {"type": "door.cross", "data": {"direction": "in"}}),
              (30.0, {"type": "door.cross", "data": {"direction": "in"}})]
    labels = [{"t": 10.0, "label": "in"}, {"t": 20.0, "label": "out"}]
    res = ev.evaluate_session(events, labels, [(t / 10, None) for t in range(400)], 1.5)
    assert res["door"]["in"] == {"tp": 1, "fn": 0, "fp": 1, "precision": 0.5, "recall": 1.0}
    assert res["door"]["out"]["fn"] == 1 and res["door"]["out"]["recall"] == 0.0
    assert res["latency"]["door"] == [0.5]


def test_cli_with_empty(files, tmp_path):
    d, empty, _ = files
    labels = write_labels(tmp_path / "zone_desk-100000.labels.jsonl", [{"t": START + 5, "label": "desk"}])
    out = tmp_path / "r.md"
    rc = ev.main(["--empty", str(empty), "--session", str(d / "zone_desk-100000.jsonl"), str(labels),
                  "--out", str(out), "--png", str(tmp_path / "c.png")])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    for h in HEADINGS:
        assert h in text


def test_help_exits_zero():
    res = subprocess.run([sys.executable, str(ROOT / "tools" / "eval" / "evaluate.py"), "--help"],
                         capture_output=True, text=True)
    assert res.returncode == 0
    assert "--session" in res.stdout
