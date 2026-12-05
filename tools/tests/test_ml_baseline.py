"""Rule-engine baseline for the ML models (card ML3, #369). Synthetic data only: a code-path check."""

import json
import pathlib
import subprocess
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.ml import baseline as bl  # noqa: E402
from tools.ml import build_dataset as bd  # noqa: E402

from bvl.sensing.synth import SCENARIOS, Segment, synth_lines, write_jsonl  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
START = 2000.0
DECISION_KEYS = {"labels", "n", "accuracy", "macro_f1", "confusion", "per_session"}


def write_labels(path, labels):
    path.write_text("".join(json.dumps({"t": START + t, "label": lab}) + "\n" for t, lab in labels),
                    encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("ml3")
    empty = d / "ml-empty-100000.jsonl"
    write_jsonl(synth_lines([], 40.0, start_ts=1000.0, seed=1), empty)
    desk = d / "ml-zones-100100.jsonl"
    write_jsonl(synth_lines([Segment(5, 25, "desk")], 30.0, start_ts=START, seed=3), desk)
    desk_labels = write_labels(d / "ml-zones-100100.labels.jsonl", [(0.0, "empty"), (5.0, "desk"), (25.0, "empty")])
    segments, duration = SCENARIOS["in"]
    cross = d / "ml-in-100200.jsonl"
    write_jsonl(synth_lines(segments, duration, start_ts=START, seed=4), cross)
    cross_labels = write_labels(d / "ml-in-100200.labels.jsonl", [(0.0, "empty"), (5.0, "in"), (6.2, "desk")])
    return d, empty, (desk, desk_labels), (cross, cross_labels)


@pytest.fixture(scope="module")
def cli_run(files):
    d, empty, s1, s2 = files
    out = d / "eval-results.md"
    out.write_text("# Evaluation results\n\n## Zone accuracy\n\nkeep me\n", encoding="utf-8")
    js = d / "ml" / "baseline.json"
    rc = bl.main(["--empty", str(empty), "--session", str(s1[0]), str(s1[1]), "--session", str(s2[0]), str(s2[1]),
                  "--out", str(out), "--json", str(js), "--config", str(ROOT / "backend" / "tests" / "fixtures" / "room_square.yaml")])
    return rc, out, js, json.loads(js.read_text(encoding="utf-8"))


def test_cli_returns_zero_and_json_has_exact_keys(cli_run):
    rc, _, _, res = cli_run
    assert rc == 0
    assert set(res) == {"date", "stride_s", "settle_s", "sessions", "presence", "zone", "count"}
    assert res["stride_s"] == 0.1 and res["settle_s"] == 1.0
    assert res["sessions"] == ["ml-zones-100100.jsonl", "ml-in-100200.jsonl"]
    assert set(res["presence"]) == set(res["count"]) == DECISION_KEYS
    assert set(res["zone"]) == DECISION_KEYS | {"pred_labels"}
    assert res["presence"]["labels"] == ["empty", "occupied"]
    assert res["count"]["labels"] == ["0", "1", "2+"]
    assert res["zone"]["labels"] == ["door", "desk", "workbench", "rack"]
    assert res["zone"]["pred_labels"] == ["door", "desk", "workbench", "rack", "none"]
    for dec in ("presence", "zone", "count"):
        r = res[dec]
        assert set(r["per_session"]) == set(res["sessions"])
        assert sum(s["n"] for s in r["per_session"].values()) == r["n"] == int(np.sum(r["confusion"]))
        for s in r["per_session"].values():
            assert set(s) == {"n", "accuracy", "macro_f1"}


def test_presence_high_and_empty_rows_counted(cli_run):
    res = cli_run[3]["presence"]
    assert res["accuracy"] > 0.9 and res["macro_f1"] > 0.9
    empty_row, occupied_row = res["confusion"]
    assert sum(empty_row) > 50          # rows labelled empty are scored, not dropped
    assert occupied_row[1] > 0.9 * sum(occupied_row)
    # rows are those of ML2: 1 s warm-up, settling windows and pre-label rows dropped
    assert res["per_session"]["ml-zones-100100.jsonl"]["n"] == 270


def test_zone_only_single_person_rows_and_none_column(cli_run):
    res = cli_run[3]["zone"]
    assert all(len(row) == 5 for row in res["confusion"])
    desk = res["confusion"][1]
    assert sum(desk) == res["n"]        # only desk was labelled; empty rows are not zone rows
    assert desk[1] > 0
    assert res["per_session"]["ml-zones-100100.jsonl"]["accuracy"] > 0.9
    assert res["n"] < cli_run[3]["presence"]["n"]


def test_count_uses_occupancy(cli_run):
    res = cli_run[3]["count"]
    # zone session: nobody crossed the door, so occupancy (and the count) stays 0 while someone is at the desk
    assert res["per_session"]["ml-zones-100100.jsonl"]["accuracy"] < 0.5
    # crossing session: the "in" brings occupancy to 1
    assert res["per_session"]["ml-in-100200.jsonl"]["accuracy"] > 0.8
    assert res["confusion"][1][0] > 0 and res["confusion"][1][1] > 0


def test_markdown_section_created_then_replaced(cli_run, files):
    _, out, _, _ = cli_run
    d, empty, s1, _ = files
    text = out.read_text(encoding="utf-8")
    assert text.count("## ML baseline") == 1
    assert "## Zone accuracy\n\nkeep me" in text
    for h in ("### Presence", "### Zone", "### Count", "| true \\ predicted | door | desk | workbench | rack | none |"):
        assert h in text
    assert "`ml-in-100200.jsonl`" in text
    rc = bl.main(["--empty", str(empty), "--session", str(s1[0]), str(s1[1]),
                  "--out", str(out), "--json", str(d / "ml" / "b2.json"), "--config", str(ROOT / "backend" / "tests" / "fixtures" / "room_square.yaml")])
    assert rc == 0
    text2 = out.read_text(encoding="utf-8")
    assert text2.count("## ML baseline") == 1
    assert "## Zone accuracy\n\nkeep me" in text2
    assert "`ml-in-100200.jsonl`" not in text2


def test_per_session_empty_like_ml2(files, tmp_path):
    d, empty, s1, _ = files
    js = tmp_path / "b.json"
    rc = bl.main(["--session", str(s1[0]), str(s1[1]), str(empty), "--out", str(tmp_path / "r.md"),
                  "--json", str(js), "--config", str(ROOT / "backend" / "tests" / "fixtures" / "room_square.yaml")])
    assert rc == 0
    res = json.loads(js.read_text(encoding="utf-8"))
    assert res["presence"]["n"] == 270 and res["presence"]["accuracy"] > 0.9
    with pytest.raises(SystemExit):
        bl.main(["--session", str(s1[0]), str(s1[1]), "--out", str(tmp_path / "r.md"), "--json", str(js),
                 "--config", str(ROOT / "backend" / "tests" / "fixtures" / "room_square.yaml")])


def test_coexists_with_ml4_models_section(tmp_path):
    from tools.ml import train

    out = tmp_path / "eval-results.md"
    train.write_section(out, "## ML models", "## ML models\n\nmodels v1\n")
    bl.write_section(out, "## ML baseline\n\nbase v1\n")
    train.write_section(out, "## ML models", "## ML models\n\nmodels v2\n")
    bl.write_section(out, "## ML baseline\n\nbase v2\n")
    text = out.read_text(encoding="utf-8")
    assert text.count("## ML models") == 1 and text.count("## ML baseline") == 1
    assert "models v2" in text and "base v2" in text and "v1" not in text


def test_replace_section_keeps_other_sections():
    sec = "## ML baseline\n\nnew\n"
    text = "# T\n\n## A\n\na\n\n## ML baseline\n\nold\n### Sub\nold too\n\n## B\n\nb\n"
    out = bl.replace_section(text, sec)
    assert out == "# T\n\n## A\n\na\n\n## ML baseline\n\nnew\n\n## B\n\nb\n"
    assert bl.replace_section(out, sec) == out
    assert bl.replace_section("# T\n", sec) == "# T\n\n## ML baseline\n\nnew\n"


def test_section_created_in_new_file(tmp_path):
    out = bl.write_section(tmp_path / "docs" / "eval-results.md", "## ML baseline\n\nx\n")
    assert out.read_text(encoding="utf-8") == "# Evaluation results\n\n## ML baseline\n\nx\n"


def test_macro_f1_hand_made():
    y_true = [0, 0, 0, 1, 1, 2]
    y_pred = [0, 0, 1, 1, 2, 2]
    # class 0: tp 2 fp 0 fn 1 -> 0.8; class 1: tp 1 fp 1 fn 1 -> 0.5; class 2: tp 1 fp 1 fn 0 -> 2/3
    assert bl.macro_f1(y_true, y_pred) == pytest.approx((0.8 + 0.5 + 2 / 3) / 3)
    assert bl.accuracy(y_true, y_pred) == pytest.approx(4 / 6)
    # a predicted-only class ("none" = 4) is not averaged in, it only costs recall
    assert bl.macro_f1([1, 1], [1, 4]) == pytest.approx(2 / 3)
    assert bl.macro_f1([], []) is None and bl.accuracy([], []) is None
    assert bl.confusion([1, 1], [1, 4], 4, 5)[1] == [0, 1, 0, 0, 1]


def test_rule_predictions():
    quiet = {"occupancy": 0, "zones": {z: {"occupied": False, "presumed": False} for z in bd.ZONES}}
    assert bl.rule_predictions(quiet, None) == (0, len(bd.ZONES), 0)
    presumed = {"occupancy": 0, "zones": {**quiet["zones"], "rack": {"occupied": False, "presumed": True}}}
    assert bl.rule_predictions(presumed, None)[0] == 1
    assert bl.rule_predictions({"occupancy": 3, "zones": quiet["zones"]}, "desk") == (1, 1, 2)
    assert bl.rule_predictions({"occupancy": 1, "zones": {}}, "rack") == (1, 3, 1)


def test_empty_decision_is_null():
    rows = {k: np.zeros(0, dtype=np.int64) for k in ("true_presence", "pred_presence", "true_zone", "pred_zone",
                                                     "true_count", "pred_count")}
    res = bl.score([("s.jsonl", rows)])
    assert res["zone"]["n"] == 0 and res["zone"]["accuracy"] is None and res["zone"]["macro_f1"] is None
    assert res["zone"]["confusion"] == [[0] * 5 for _ in range(4)]


def test_row_times_match_ml2():
    lines = synth_lines([], 3.0, start_ts=START, seed=5)
    ts, _, _ = bd.feature_rows(lines, bd.DEFAULT_LINKS, stride_s=0.1)
    assert bl.row_times(lines, 0.1) == list(ts)


def test_help_exits_zero():
    res = subprocess.run([sys.executable, str(ROOT / "tools" / "ml" / "baseline.py"), "--help"],
                         capture_output=True, text=True)
    assert res.returncode == 0
    assert "--session" in res.stdout and "--json" in res.stdout
