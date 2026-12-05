"""Dataset builder for the ML models (card ML2, #368)."""

import json
import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.ml import build_dataset as bd  # noqa: E402

from bvl.sensing.synth import Segment, synth_lines, write_jsonl  # noqa: E402

LINKS = ["0-1", "2-3", "0-3", "0-2", "1-3"]
START = 1000.0


def write_labels(path, labels):
    path.write_text("".join(json.dumps({"t": START + t, "label": lab}) + "\n" for t, lab in labels),
                    encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("ml")
    empty = d / "ml-empty-a-100000.jsonl"
    write_jsonl(synth_lines([], 20.0, start_ts=START, seed=1), empty)
    desk = d / "ml-zones-a-100100.jsonl"
    write_jsonl(synth_lines([Segment(5, 15, "desk")], 20.0, start_ts=START, seed=2), desk)
    desk_labels = write_labels(d / "ml-zones-a-100100.labels.jsonl",
                               [(0.0, "empty"), (5.0, "desk"), (9.0, "still_on"), (12.0, "still_off"),
                                (15.0, "empty")])
    two = d / "ml-two-a-100200.jsonl"
    write_jsonl(synth_lines([Segment(3, 12, "rack"), Segment(3, 12, "desk")], 15.0, start_ts=START, seed=3), two)
    two_labels = write_labels(d / "ml-two-a-100200.labels.jsonl",
                              [(1.0, "count0"), (3.0, "count2plus"), (3.0, "rack"), (8.0, "in"),
                               (12.0, "empty")])
    return d, empty, (desk, desk_labels), (two, two_labels)


@pytest.fixture(scope="module")
def data(files):
    _, empty, s1, s2 = files
    return bd.build([s1, s2], str(empty), links=LINKS, stride_s=0.1, settle_s=1.0)


def test_shapes_and_no_nan(data):
    n = len(data["t"])
    assert n > 100
    assert data["X"].shape == data["X_raw"].shape == (n, len(LINKS) * 11)
    for k in ("y_presence", "y_zone", "y_count", "y_still", "session_id"):
        assert data[k].shape == (n,)
    assert np.isfinite(data["X"]).all()
    assert list(data["feature_names"])[:2] == ["0-1:score", "0-1:mad"]
    assert list(data["session_names"]) == ["ml-zones-a-100100.jsonl", "ml-two-a-100200.jsonl"]


def test_labels_follow_the_timeline(data):
    s0 = data["session_id"] == 0
    t = data["t"][s0] - START
    pres, zone, count, still = (data[k][s0] for k in ("y_presence", "y_zone", "y_count", "y_still"))
    inside = (t >= 6.0) & (t < 15.0)
    assert np.all(pres[inside] == 1) and np.all(count[inside] == 1)
    assert np.all(zone[inside] == bd.ZONES.index("desk"))
    empty = (t >= 1.0) & (t < 5.0)
    assert np.all(pres[empty] == 0) and np.all(zone[empty] == -1) and np.all(count[empty] == 0)
    assert np.all(still[(t >= 9.0) & (t < 12.0)] == 1)
    assert np.all(still[(t >= 12.0) & (t < 15.0)] == 0)


def test_settling_windows_dropped(data):
    t = data["t"][data["session_id"] == 0] - START
    for change in (5.0, 15.0):
        assert not np.any((t >= change) & (t < change + 1.0 - 1e-9))
    assert np.any((t >= 6.0) & (t < 6.2))


def test_two_people_count_and_zone(data):
    s1 = data["session_id"] == 1
    t = data["t"][s1] - START
    two = (t >= 4.0) & (t < 12.0)
    assert np.all(data["y_count"][s1][two] == 2)
    assert np.all(data["y_zone"][s1][two] == -1)          # zone is only labelled with one person inside
    assert np.all(data["y_presence"][s1][two] == 1)


def test_motion_shows_in_features(data):
    s0 = data["session_id"] == 0
    t = data["t"][s0] - START
    i = list(data["feature_names"]).index("0-1:score")      # desk side link
    moving = data["X"][s0][(t >= 7) & (t < 14), i]
    quiet = data["X"][s0][(t >= 1) & (t < 5), i]
    assert np.median(moving) > np.median(quiet) + 3


def test_label_states_rules():
    states = bd.label_states([{"t": 1, "label": "desk"}, {"t": 2, "label": "count2plus"},
                              {"t": 3, "label": "in"}, {"t": 4, "label": "count1"}, {"t": 5, "label": "0"}])
    assert [s["count"] for _, s, _ in states] == [1, 2, 1]
    assert bd.label_at(states, 0.5, 1.0) is None                       # before the first label
    assert bd.label_at(states, 1.5, 1.0) is None                       # settling
    assert bd.label_at(states, 3.5, 1.0)["count"] == 2
    assert bd.label_at(states, 9.0, 1.0)["zone"] == bd.ZONES.index("desk")


def test_count0_after_zone_means_empty():
    states = bd.label_states([{"t": 1, "label": "rack"}, {"t": 5, "label": "count0"}])
    row = bd.label_at(states, 9.0, 1.0)
    assert row == {"presence": 0, "zone": -1, "count": 0, "still": 0}


def test_cli_writes_npz(files, tmp_path, capsys):
    _, empty, (raw, labels), _ = files
    out = tmp_path / "dataset.npz"
    rc = bd.main(["--empty", str(empty), "--session", str(raw), str(labels), "--out", str(out),
                  "--config", str(pathlib.Path(__file__).resolve().parents[2] / "config" / "room.yaml")])
    assert rc == 0
    z = np.load(out)
    assert z["X"].shape[0] == z["y_count"].shape[0] > 0
    assert list(z["links"]) == LINKS
    assert "ml-zones-a-100100.jsonl" in capsys.readouterr().out


def test_foil_rows_dropped():
    states = bd.label_states([{"t": 1, "label": "desk"}, {"t": 4, "label": "foil_on"}, {"t": 6, "label": "foil_off"}])
    assert bd.label_at(states, 3.0, 1.0) is not None
    assert bd.label_at(states, 5.0, 1.0) is None
    assert bd.label_at(states, 7.0, 1.0) is not None


def test_badge_and_point_events_are_ignored():
    base = [{"t": 1, "label": "empty"}]
    extra = base + [{"t": 3, "label": "badge"}, {"t": 4, "label": "tailgate"}, {"t": 5, "label": "in"}]
    assert bd.label_states(extra) == bd.label_states(base)
    row = bd.label_at(bd.label_states(extra), 9.0, 1.0)
    assert row == {"presence": 0, "zone": -1, "count": 0, "still": 0}
