"""ML9 intruder-score evaluation (#383) on tiny simulated sessions: a code-path check, never a result."""

import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ml import eval_intruder as ev  # noqa: E402
from tools.ml import fit_intruder as fi  # noqa: E402
from tools.ml import simulate as sim  # noqa: E402

T0 = 1_800_000_000.0
SQUARE = ROOT / "backend" / "tests" / "fixtures" / "room_square.yaml"   # the 2-board layout the simulator scripts


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    """Three 1-minute sessions: someone enters without a badge, someone enters after a badge, empty."""
    d = tmp_path_factory.mktemp("ml9")
    room = sim.Room.load(SQUARE)
    out = []
    for idx, badge in ((1, False), (5, True), (0, False)):
        s = sim.make_session(room, idx, seed=3, minutes=1.0, t0=T0 + idx * 1000)
        labels = list(s["labels"])
        first = next((x["t"] for x in labels if x["label"] == "count1"), None)
        if first is not None:
            if badge:
                labels.append({"t": first - 3.0, "label": "badge"})
            labels.append({"t": first, "label": "in"})
        stem = d / f"s{idx}"
        sim.write_raw(s["raw"], f"{stem}.jsonl")
        sim.write_labels(labels, f"{stem}.labels.jsonl")
        sim.write_raw(s["empty"], f"{stem}.empty.jsonl")
        out.append((str(stem) + ".jsonl", str(stem) + ".labels.jsonl"))
    return d, out


def test_positives_from_labels():
    labels = [{"t": 10.0, "label": "badge"}, {"t": 13.0, "label": "in"}, {"t": 30.0, "label": "in"},
              {"t": 50.0, "label": "tailgate"}, {"t": 60.0, "label": "badge"}, {"t": 66.0, "label": "in"}]
    assert ev.positives(labels) == [("intruder", 30.0), ("tailgate", 50.0), ("intruder", 66.0)]


def test_rises_and_session_score():
    tl = [{"t": float(t), "level": lv, "score": 0.0, "reasons": []}
          for t, lv in enumerate(["low", "high", "high", "low", "elevated", "high", "low"])]
    assert ev.rises(tl) == [1.0, 5.0]
    s = ev.score_session("x", tl, [{"t": 1.5, "label": "in"}], detect_s=2.0)
    assert s["positives"][0]["detected"] and s["positives"][0]["latency_s"] == -0.5
    assert s["false_alarms"] == 1 and not s["normal"]


def test_eval_runs_on_simulated_sessions(files, tmp_path, capsys):
    d, sessions = files
    out = tmp_path / "eval.json"
    args = ["--empty", str(d / "s1.empty.jsonl"), "--out", str(out), "--config", str(SQUARE)]
    for raw, lab in sessions:
        args += ["--session", raw, lab]
    assert ev.main(args) == 0
    text = capsys.readouterr().out
    assert "SIMULATED" in text and "NOT a result" in text
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["simulated"] is True
    by = {s["name"]: s for s in res["sessions"]}
    assert by["s1.jsonl"]["positives"][0]["kind"] == "intruder"
    assert by["s1.jsonl"]["positives"][0]["detected"]                  # unbadged entry -> high
    assert by["s5.jsonl"]["normal"] and by["s5.jsonl"]["false_alarms"] == 0   # badged entry -> no alarm
    assert by["s0.jsonl"]["max_score"] == 0.0                          # empty room stays at 0
    assert res["summary"]["intruder"]["recall"] == 1.0
    assert res["summary"]["normal"]["false_alarms_per_hour"] == 0.0


def test_fit_keeps_target_on_simulated(files):
    d, sessions = files
    res = ev.evaluate(str(d / "s1.empty.jsonl"), sessions, config=SQUARE, keep_timeline=True)
    from bvl.sensing.ml.intruder import merge_config

    out = fi.fit(res["sessions"], merge_config(None), grid=(0.5, 0.9))
    assert out["meets_target"] and out["summary"]["intruder"]["recall"] == 1.0
    assert set(out["weights"]) == {"ghost", "excess", "desk", "anomaly"}


def test_eval_with_anomaly_model(files, tmp_path):
    """The ML8 term runs through the same live AnomalyFeed (model fitted on the empty recording here)."""
    import numpy as np

    from bvl.sensing.ml.anomaly import AnomalyModel, fit_params, score_params
    from tools.ml.build_dataset import feature_rows, load_links, load_raw

    d, sessions = files
    links = load_links(SQUARE)
    _, X, names = feature_rows(load_raw(d / "s1.empty.jsonl"), links, stride_s=0.5)
    params = fit_params(X)
    params["calib"] = np.sort(score_params(params, X))
    path = tmp_path / "anomaly.npz"
    AnomalyModel(params, {"feature_names": names, "threshold": 0.99, "method": "pca_maha"}).save(path)
    res = ev.evaluate(str(d / "s1.empty.jsonl"), sessions[2:], anomaly_model=str(path), config=SQUARE,
                      keep_timeline=True)
    tl = res["sessions"][0]["timeline"]
    assert res["anomaly_model"] == str(path)
    assert all(0.0 <= r["evidence"]["anomaly"] <= 1.0 for r in tl)
