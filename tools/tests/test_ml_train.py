"""Training of the presence / zone / count models (card ML4, #370)."""

import json
import pathlib
import sys
import time

import numpy as np
import pytest

pytest.importorskip("sklearn")

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ml import train as tr  # noqa: E402
from tools.ml.augment import augment  # noqa: E402

from bvl.sensing.ml.features import feature_names  # noqa: E402
from bvl.sensing.ml.model import SensingModel  # noqa: E402

LINKS = ["0-1", "2-3", "0-3", "0-2", "1-3"]
NAMES = feature_names(LINKS)
F = len(NAMES)
SCORE_COLS = [NAMES.index(f"{link}:score") for link in LINKS]


def make_data(n_sessions=4, per_class=60, seed=0, offset=0.0, drop_count2=False, tag=False):
    """Separable synthetic table: presence/count follow overall motion, zone follows which link moves."""
    rng = np.random.default_rng(seed)
    X, yp, yz, yc, sid = [], [], [], [], []
    for s in range(n_sessions):
        for cls in range(6):                          # 0 empty, 1..4 one person in zone 0..3, 5 two people
            if drop_count2 and cls == 5:
                continue
            x = rng.normal(0, 0.5, (per_class, F))
            x[:, NAMES.index("0-1:missing")] = 0
            if 1 <= cls <= 4:
                x[:, SCORE_COLS[cls - 1]] += 8 + offset
                x[:, SCORE_COLS[4]] += 3
            if cls == 5:
                x[:, SCORE_COLS] += 9 + offset
            X.append(x)
            yp += [int(cls > 0)] * per_class
            yz += [cls - 1 if 1 <= cls <= 4 else -1] * per_class
            yc += [0 if cls == 0 else (2 if cls == 5 else 1)] * per_class
            sid += [s] * per_class
    X = np.vstack(X)
    if tag:                                           # last column (1-3:low_rate) tags the session (LOSO test only)
        X[:, -1] = np.array(sid, dtype=float)
    return {"X": X, "y_presence": np.array(yp), "y_zone": np.array(yz), "y_count": np.array(yc),
            "session_id": np.array(sid), "session_names": np.array([f"s{i}" for i in range(n_sessions)]),
            "feature_names": np.array(NAMES), "baseline_median": np.zeros(F), "baseline_scale": np.ones(F)}


FAST = dict(pre_epochs=40, ft_epochs=20, aug_copies=1)


def test_macro_f1_and_accuracy():
    assert tr.macro_f1([0, 0, 1, 1], [0, 0, 1, 1]) == 1.0
    assert tr.macro_f1([0, 0, 1, 1], [0, 1, 1, 1]) == pytest.approx((2 / 3 + 0.8) / 2)
    assert tr.macro_f1([], []) is None
    assert tr.accuracy([1, 2, 2], [1, 2, 0]) == pytest.approx(2 / 3)
    assert tr.confusion([0, 1, 1], [0, 0, 1], 2) == [[1, 0], [1, 1]]


def test_decide_rule():
    res = {"ml": {"macro_f1": 0.80}}
    assert tr.decide(res, 0.70, 0.05)[0] is True
    assert tr.decide(res, 0.76, 0.05)[0] is False
    assert tr.decide(res, None, 0.05)[0] is False
    assert tr.decide({"ml": {"macro_f1": None}, "note": "x"}, 0.1, 0.05)[0] is False


def test_leave_one_session_out_never_trains_on_the_held_out_session(monkeypatch):
    seen = []
    real_finetune = tr.finetune

    def spy(base, X, y, **kw):
        seen.append(set(np.unique(X[:, -1]).astype(int)))
        return real_finetune(base, X, y, **kw)

    monkeypatch.setattr(tr, "finetune", spy)
    data = make_data(n_sessions=3, per_class=20, tag=True)
    tr.evaluate_decision("presence", data, None, seed=0, pre_epochs=5, ft_epochs=3, ft_lr=1e-3, aug_copies=0)
    folds = [s for s in seen]
    assert len(folds) == 6                                  # 3 folds x (ML + real-only)
    for held_out, train_sets in zip([0, 0, 1, 1, 2, 2], folds):
        assert held_out not in train_sets


def test_train_all_adopts_when_numbers_say_so_and_roundtrips(tmp_path):
    real = make_data(n_sessions=3, seed=1)
    sim = make_data(n_sessions=4, seed=2, offset=2.0)
    baseline = {"presence": {"macro_f1": 0.5}, "zone": {"macro_f1": 0.99}, "count": {"macro_f1": None}}
    model, scores = tr.train_all(real, sim, baseline, seed=0, **FAST)
    assert scores["presence"]["ml"]["macro_f1"] > 0.9 and scores["presence"]["pretrained"]
    assert model.adopted == {"presence": True, "zone": False, "count": False}
    assert "does not beat" in scores["zone"]["reason"] or scores["zone"]["ml"]["macro_f1"] >= 1.04
    assert "no rule baseline" in scores["count"]["reason"]
    path = model.save(tmp_path / "m.joblib")
    again = SensingModel.load(path, feature_names=NAMES)
    x = real["X"][real["y_zone"] == 2][0]
    out = again.predict(x)
    assert out["presence"][0] == "occupied" and out["zone"][0] == "workbench"
    assert 0.0 <= out["count"][1] <= 1.0
    t0 = time.perf_counter()
    for _ in range(200):
        again.predict(x)
    assert (time.perf_counter() - t0) / 200 < 0.002


def test_finetune_falls_back_when_a_class_is_missing():
    real = make_data(n_sessions=2, seed=3, drop_count2=True)       # no 2+ rows in the real data
    sim = make_data(n_sessions=2, seed=4)
    model, scores = tr.train_all(real, sim, None, seed=0, decisions=("count",), **FAST)
    assert "count" in model.models and scores["count"]["ml"]["n"] > 0


def test_load_rejects_bad_files(tmp_path):
    assert SensingModel.load(tmp_path / "missing.joblib") is None
    bad = tmp_path / "bad.joblib"
    bad.write_bytes(b"not a model")
    assert SensingModel.load(bad) is None
    real = make_data(n_sessions=2, per_class=15)
    model, _ = tr.train_all(real, None, None, seed=0, decisions=("presence",), **FAST)
    path = model.save(tmp_path / "m.joblib")
    assert SensingModel.load(path, feature_names=NAMES[:-1]) is None


def test_augment_shapes_and_missing_flag():
    X = np.ones((10, F))
    X[:, [NAMES.index(f"{link}:missing") for link in LINKS]] = 0
    A, idx = augment(X, NAMES, copies=3, drop_p=0.5, seed=0)
    assert A.shape == (30, F) and list(idx[:10]) == list(range(10))
    miss = NAMES.index("0-3:missing")
    gone = A[:, miss] == 1
    assert gone.any() and (~gone).any()
    assert np.all(A[gone, NAMES.index("0-3:score")] == 0)
    flags = [j for j, n in enumerate(NAMES) if n.endswith((":missing", ":low_rate"))]
    assert set(np.unique(A[:, flags])) <= {0.0, 1.0}
    assert augment(X, NAMES, copies=0)[0].shape[0] == 0


def test_write_section_replaces_not_duplicates(tmp_path):
    p = tmp_path / "eval.md"
    p.write_text("# Evaluation results\n\n## ML baseline\nold base\n\n## Other\nkeep\n", encoding="utf-8")
    tr.write_section(p, "## ML models", "## ML models\nfirst\n")
    tr.write_section(p, "## ML models", "## ML models\nsecond\n")
    tr.write_section(p, "## ML baseline", "## ML baseline\nnew base\n")
    text = p.read_text(encoding="utf-8")
    assert text.count("## ML models") == 1 and "second" in text and "first" not in text
    assert "new base" in text and "old base" not in text and "## Other\nkeep" in text


def test_cli_writes_model_and_report(tmp_path):
    real_p, sim_p, bl_p = tmp_path / "real.npz", tmp_path / "sim.npz", tmp_path / "baseline.json"
    np.savez(real_p, **make_data(n_sessions=2, per_class=15, seed=5))
    np.savez(sim_p, **make_data(n_sessions=2, per_class=15, seed=6))
    bl_p.write_text(json.dumps({"presence": {"macro_f1": 0.5}}), encoding="utf-8")
    out, rep = tmp_path / "m.joblib", tmp_path / "eval.md"
    rc = tr.main(["--real", str(real_p), "--sim", str(sim_p), "--baseline", str(bl_p), "--out", str(out),
                  "--report", str(rep), "--pretrain-epochs", "5", "--finetune-epochs", "3", "--aug-copies", "1"])
    assert rc == 0 and out.exists()
    text = rep.read_text(encoding="utf-8")
    assert "## ML models" in text and "| presence |" in text and "leave-one-session-out" in text


def test_end_to_end_from_simulated_recordings(tmp_path):
    from tools.ml import build_dataset as bd
    from tools.ml import simulate as sim

    sim_dir = tmp_path / "sim"
    assert sim.main(["--out", str(sim_dir), "--sessions", "3", "--minutes", "0.5"]) == 0
    assert len(bd.sim_sessions(sim_dir)) == 3
    npz = tmp_path / "sim.npz"
    assert bd.main(["--sim-dir", str(sim_dir), "--out", str(npz), "--stride-s", "0.5"]) == 0
    data = tr.load_npz(npz)
    assert len(data["session_names"]) == 3 and data["X"].shape[1] == len(data["feature_names"])
    model, scores = tr.train_all(data, data, None, seed=0, decisions=("presence",), pre_epochs=5, ft_epochs=3,
                                 aug_copies=0)
    out = model.predict(data["X"][0])
    assert out["presence"] is not None and out["zone"] is None


def test_session_with_the_only_extra_classes_is_still_scored_when_pretrained():
    """Held out: the one session with every zone. The others hold one zone only; with pretraining (rehearsal of the
    simulated rows) the fold is scored, and the real-only variant can only say the single class it saw."""
    real = make_data(n_sessions=3, per_class=20, seed=3)
    keep = (real["session_id"] == 0) | np.isin(real["y_zone"], [-1, 1])     # sessions 1, 2: desk only
    real = {k: (v[keep] if isinstance(v, np.ndarray) and len(v) == len(keep) else v) for k, v in real.items()}
    sim = make_data(n_sessions=2, per_class=20, seed=4)
    ev = tr.evaluate_decision("zone", real, sim, seed=0, pre_epochs=10, ft_epochs=5, ft_lr=1e-3, aug_copies=0)
    res = ev["result"]
    assert res["skipped_sessions"] == []
    assert res["ml"]["n"] == int(np.sum(real["y_zone"] >= 0))                # every zone row is scored
    no_pre = tr.evaluate_decision("zone", real, None, seed=0, pre_epochs=10, ft_epochs=5, ft_lr=1e-3,
                                  aug_copies=0)["result"]
    assert no_pre["skipped_sessions"] == [0]
