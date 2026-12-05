"""Demo-morning refit (card ML7, #373), on simulated sessions only."""

import pathlib
import sys

import numpy as np
import pytest

pytest.importorskip("sklearn")

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ml import build_dataset as bd  # noqa: E402
from tools.ml import refit as rf  # noqa: E402
from tools.ml import simulate as sim  # noqa: E402
from tools.ml import train as tr  # noqa: E402

from bvl.sensing.ml.model import SensingModel  # noqa: E402


@pytest.fixture(scope="module")
def setup(tmp_path_factory):
    d = tmp_path_factory.mktemp("refit")
    sat, sun = d / "sat", d / "sun"
    assert sim.main(["--out", str(sat), "--sessions", "3", "--minutes", "0.5", "--seed", "1"]) == 0
    assert sim.main(["--out", str(sun), "--sessions", "3", "--minutes", "0.5", "--seed", "2"]) == 0
    links = bd.load_links(ROOT / "config" / "room.yaml")
    sat_data = bd.build(bd.sim_sessions(sat), None, links=links, stride_s=0.5)
    model, _ = tr.train_all(sat_data, None, {"presence": {"macro_f1": 0.0}}, seed=0, pre_epochs=5, ft_epochs=5,
                            aug_copies=0)
    path = model.save(d / "data" / "ml" / "sensing_model.joblib")
    np.savez(d / "sat.npz", **sat_data)
    sun_sessions = bd.sim_sessions(sun)
    sun_data = bd.build(sun_sessions, None, links=links, stride_s=0.5)
    return {"dir": d, "path": path, "model": model, "sat": sat_data, "sun": sun_data, "sun_sessions": sun_sessions}


def weights(m):
    return np.concatenate([w.ravel() for w in m.coefs_])


def test_refit_changes_weights_keeps_flags_and_classes(setup):
    model = SensingModel.load(setup["path"])
    new, report = rf.refit(model, setup["sun"], epochs=3, lr=1e-3, rehearsal_data=setup["sat"])
    for d in ("presence", "zone", "count"):
        if d in model.models:
            assert not np.allclose(weights(model.models[d]), weights(new.models[d]))
            assert list(new.models[d].classes_) == list(model.models[d].classes_)
    assert new.adopted == model.adopted
    assert report["presence"]["before"]["n"] > 0 and report["presence"]["after"]["accuracy"] is not None
    assert new.bundle["refits"][-1]["re_evaluated"] is False
    assert new.bundle["baseline"]["median"] == [float(x) for x in setup["sun"]["baseline_median"]]


def test_classes_missing_today_are_kept(setup):
    model = SensingModel.load(setup["path"])
    data = dict(setup["sun"])
    data["y_count"] = np.where(data["y_count"] == 2, -1, data["y_count"])        # nobody brought a friend
    new, _ = rf.refit(model, data, epochs=2, lr=1e-3)
    assert list(new.models["count"].classes_) == list(model.models["count"].classes_)


def test_re_evaluate_follows_the_adoption_rule(setup):
    model = SensingModel.load(setup["path"])
    easy = {d: {"macro_f1": 0.0} for d in ("presence", "zone", "count")}
    hard = {d: {"macro_f1": 1.0} for d in ("presence", "zone", "count")}
    new_easy, rep = rf.refit(model, setup["sun"], epochs=2, lr=1e-3, re_eval=True, baseline=easy)
    new_hard, _ = rf.refit(model, setup["sun"], epochs=2, lr=1e-3, re_eval=True, baseline=hard)
    for d in model.models:
        if rep[d].get("re_evaluated", {}).get("macro_f1") is not None:
            assert new_easy.adopted[d] is (rep[d]["re_evaluated"]["macro_f1"] >= 0.05)
            assert new_hard.adopted[d] is False
    assert "reason" in rep["presence"]


def test_other_features_are_refused(setup):
    model = SensingModel.load(setup["path"])
    data = dict(setup["sun"])
    data["feature_names"] = np.array(list(data["feature_names"])[::-1])
    with pytest.raises(ValueError):
        rf.refit(model, data)


def test_cli_backs_up_writes_and_loads(setup, capsys):
    d = setup["dir"]
    raw, labels, empty = setup["sun_sessions"][1]
    rc = rf.main(["--empty", empty, "--session", raw, labels, "--session", *setup["sun_sessions"][2],
                  "--model", str(setup["path"]), "--rehearsal", str(d / "sat.npz"), "--epochs", "2",
                  "--stride-s", "0.5", "--re-evaluate", "--baseline", str(d / "missing.json")])
    assert rc == 0
    backups = list(setup["path"].parent.glob("sensing_model.*-*.joblib"))
    assert len(backups) == 1 and SensingModel.load(backups[0]) is not None
    again = SensingModel.load(setup["path"], feature_names=setup["model"].feature_names)
    assert again is not None and again.bundle["refits"]
    out = capsys.readouterr().out
    assert "backup:" in out and "refit done in" in out and "acc before" in out


def test_cli_without_model_fails_cleanly(tmp_path, setup):
    raw, labels, empty = setup["sun_sessions"][0]
    assert rf.main(["--empty", empty, "--session", raw, labels, "--model", str(tmp_path / "none.joblib")]) == 2


def test_backup_name(tmp_path):
    import datetime as dt

    p = tmp_path / "sensing_model.joblib"
    p.write_bytes(b"x")
    b = rf.backup(p, dt.datetime(2026, 12, 6, 9, 41, 5))
    assert b.name == "sensing_model.20261206-094105.joblib" and b.read_bytes() == b"x"

