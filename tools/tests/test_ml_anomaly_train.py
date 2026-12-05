"""Odd-behaviour anomaly score, training side (card ML8, #379). Simulated sessions: sanity checks only."""

import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ml import simulate as sim  # noqa: E402
from tools.ml import train_anomaly as ta  # noqa: E402

from bvl.sensing.ml.anomaly import AnomalyModel  # noqa: E402

ROOM = sim.Room.load(ROOT / "config" / "room.yaml")
STRIDE = 0.2
SECONDS = 50.0
FOIL = (25.0, 40.0)          # seconds into session 2
T0 = 1_800_000_000.0


def sim_session(idx, models, t0, kind):
    """One simulated session in a fixed room (``models``), like ``simulate.make_session`` but sharing the room."""
    rng = np.random.default_rng([11, idx])
    people = [sim.Person(p, float(rng.uniform(*sim.WALK_SPEED)), float(rng.uniform(*sim.MICRO_HZ)),
                         float(rng.uniform(*sim.MICRO_M))) for p in sim.make_plans(kind, SECONDS, rng)]
    t_grid, pos, still = sim.simulate_people(ROOM, people, SECONDS, rng)
    labels = sim.labels_from_people(ROOM, t_grid, pos, still, t0)
    raw = sim.radio_lines(ROOM, models, t_grid, pos, SECONDS, t0, rng, sim.DEFAULT_CHIPS)
    return raw, labels


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("ml8")
    models = sim._stream_models(ROOM, np.random.default_rng(5))
    out = []
    for i, kind in enumerate(["empty", "tour", "tour", "mixed"]):
        t0 = T0 + i * 1000.0
        raw, labels = sim_session(i, models, t0, kind)
        if i == 2:          # board N3 wrapped in foil
            raw = ta.inject_foil(raw, 3, t0 + FOIL[0], t0 + FOIL[1], seed=1)
            labels = labels + [{"t": t0 + FOIL[0], "label": "foil_on"}, {"t": t0 + FOIL[1], "label": "foil_off"}]
        stem = d / f"sim-{i:03d}"
        sim.write_raw(raw, f"{stem}.jsonl")
        sim.write_labels(labels, f"{stem}.labels.jsonl")
        out.append((str(stem) + ".jsonl", str(stem) + ".labels.jsonl"))
    return d, out


@pytest.fixture(scope="module")
def sessions(files):
    _, paths = files
    return [ta.load_session(raw, labels, ROOM.links, stride_s=STRIDE) for raw, labels in paths]


@pytest.fixture(scope="module")
def trained(sessions):
    return ta.train(sessions, stride_s=STRIDE, k=3, n=5)


def test_odd_intervals_from_labels():
    labels = [{"t": 10.0, "label": "foil_on"}, {"t": 20.0, "label": "foil_off"}, {"t": 30.0, "label": "tailgate"},
              {"t": 40.0, "label": "desk"}, {"t": 50.0, "label": "foil_on"}]
    assert ta.odd_intervals(labels, 60.0, tailgate_before_s=2, tailgate_after_s=5) == [
        ("foil", 10.0, 20.0), ("tailgate", 28.0, 35.0), ("foil", 50.0, 60.0)]


def test_masks(sessions):
    s = sessions[2]
    t = s["t"] - s["t"][0]
    assert s["odd_mask"]["foil"].any() and not s["odd_mask"]["tailgate"].any()
    assert not (s["normal"] & s["odd_mask"]["foil"]).any()
    near = (s["t"] >= T0 + 2000 + FOIL[0] - 5) & (s["t"] <= T0 + 2000 + FOIL[1] + 5)
    assert not (s["normal"] & near).any()
    assert not s["normal"][t < 9.0].any()          # warm-up dropped
    assert sessions[0]["normal"].sum() > 100 and not sessions[0]["odd"]


def test_loso_never_mixes_sessions(sessions):
    folds = list(ta.loso_folds(sessions))
    assert [i for i, _ in folds] == list(range(len(sessions)))
    for i, train in folds:
        assert i not in train and train
        X = ta.normal_matrix(sessions, train)
        assert len(X) == sum(int(sessions[j]["normal"].sum()) for j in train)


def test_foil_scores_above_held_out_normal(trained):
    model, report = trained
    assert report["meta"]["simulated"] is True
    assert report["auc"]["foil"] > 0.95
    assert [f["held_out"] for f in report["folds"]] == [f"sim-{i:03d}.jsonl" for i in range(4)]
    for f in report["folds"]:
        assert f["held_out"] not in f["train"]
    for name, r in report["results"].items():
        assert r["foil"]["detected"] == 1, name
        assert r["fa_per_hour"] is not None and r["fa_per_hour"] <= 1.0
        assert 0.5 <= r["threshold"] < 1.0
    assert set(report["results"]) == {"1of1", "3of5"}
    assert model.threshold == report["results"]["3of5"]["threshold"]


def test_injected_foil_scores_higher_than_held_out(sessions):
    """Model fitted without the foil session: foil windows score above every held-out normal window's median."""
    from bvl.sensing.ml.anomaly import fit_params, score_params
    params = fit_params(ta.normal_matrix(sessions, [0, 1, 3]))
    s = sessions[2]
    sc = score_params(params, s["X"])
    assert np.median(sc[s["odd_mask"]["foil"]]) > np.percentile(sc[s["normal"]], 99)


def test_model_round_trip(trained, sessions, tmp_path):
    model, _ = trained
    path = tmp_path / "anomaly_model.npz"
    model.save(path)
    assert path.stat().st_size < 1_000_000
    again = AnomalyModel.load(path, sessions[0]["feature_names"])
    assert again is not None
    X = sessions[1]["X"][:50]
    np.testing.assert_allclose(again.score_batch(X)[0], model.score_batch(X)[0])
    assert again.meta["sessions"] == model.meta["sessions"]


def test_persist_and_onsets():
    f = np.array([1, 1, 0, 0, 0, 1, 1, 1, 0, 0], dtype=bool)
    p = ta.persist(f, 2, 3)
    assert list(p) == [False, True, True, False, False, False, True, True, True, False]
    t = np.arange(10.0)
    assert list(ta.alarm_onsets(t, p, merge_s=10.0)) == [1]
    assert list(ta.alarm_onsets(t, p, merge_s=2.0)) == [1, 6]


def test_auc():
    assert ta.auc(np.array([3.0, 4.0]), np.array([1.0, 2.0])) == 1.0
    assert ta.auc(np.array([1.0]), np.array([1.0])) == 0.5
    assert ta.auc(np.zeros(0), np.ones(3)) is None


def test_cli_writes_model_and_report(files, tmp_path, capsys):
    _, paths = files
    out, rep = tmp_path / "m.npz", tmp_path / "r.json"
    args = ["--empty", paths[0][0], "--out", str(out), "--report", str(rep), "--stride-s", "0.5"]
    for raw, labels in paths[1:]:
        args += ["--session", raw, labels]
    assert ta.main(args) == 0
    assert AnomalyModel.load(out) is not None
    report = json.loads(rep.read_text())
    assert report["meta"]["method"] == "pca_maha" and len(report["sessions"]) == 4
    assert "SIMULATED" in capsys.readouterr().out
