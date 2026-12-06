"""The REAL sensing model shipped in models/real/ (config/room.yaml sensing.ml.model; ML11, #395).

Fine-tuned on the real ML11 sessions, pretrained on simulated ones. Its adoption flags are the ML4 rule's verdict on
held-out real sessions, recorded in ``meta.decisions``. These tests fail when the room layout (room.yaml links)
changes without a retrained model, when the flags and the recorded verdict disagree, or when an unadopted decision
would change what the rules decide.
"""

import copy
import json
import pathlib
import sys

import numpy as np
import pytest
import yaml

pytest.importorskip("sklearn")

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl.sensing.ml.features import feature_names  # noqa: E402
from bvl.sensing.ml.live import ml_config  # noqa: E402
from bvl.sensing.ml.model import DECISIONS, SensingModel  # noqa: E402

CONFIG = ROOT / "config" / "room.yaml"
SHIPPED_REL = "models/real/sensing_model.joblib"
SHIPPED = ROOT / SHIPPED_REL
ANOMALY = ROOT / "models" / "real" / "anomaly_model.npz"
T0 = 1_800_000_000.0
_STAMP = __import__("re").compile(r"\d{6}")              # an HHMMSS recording stamp


def _cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def model() -> SensingModel:
    m = SensingModel.load(SHIPPED, feature_names(list(_cfg()["links"])))
    assert m is not None, ("models/real/sensing_model.joblib does not load for the current room.yaml links: "
                           "retrain it after a layout change")
    return m


def test_room_yaml_points_at_the_real_model():
    ml = ml_config(_cfg().get("sensing"))
    assert ml["model"] == SHIPPED_REL
    assert not str(ml["baseline"]).startswith("models/")
    assert (ROOT / "models" / "sim" / "sensing_model.joblib").exists()    # the simulated reference stays


def test_files_are_small():
    assert SHIPPED.stat().st_size < 1_200_000 and ANOMALY.stat().st_size < 1_200_000


def test_features_match_current_links(model):
    assert model.feature_names == feature_names(list(_cfg()["links"]))
    assert set(model.models) == set(DECISIONS)
    assert list(model.baseline["names"]) == model.feature_names


def test_meta_real_and_adoption_is_the_recorded_verdict(model):
    meta = model.bundle["meta"]
    assert meta["source"] == "real"
    assert meta["links"] == list(_cfg()["links"])
    assert meta["pretrain"].startswith("sim seed 0")
    assert meta["label_fixes"]
    for d in DECISIONS:
        rec = meta["decisions"][d]
        assert model.adopted[d] is rec["adopted"]
        margin = float(meta["margin"])
        rule = rec["rules_macro_f1"] is not None and rec["ml_macro_f1"] >= rec["rules_macro_f1"] + margin
        assert rec["adopted"] is rule, f"{d}: flag differs from the ML4 rule on the recorded numbers"


def test_no_recording_names_or_times_in_the_files(model):
    names = list(model.bundle["sessions"]) + list(model.bundle["meta"]["sessions"])
    assert names and not any(_STAMP.search(n) for n in names)
    from bvl.sensing.ml.anomaly import AnomalyModel

    am = AnomalyModel.load(ANOMALY, feature_names(list(_cfg()["links"])))
    assert am is not None
    assert not any(_STAMP.search(s) for s in am.meta.get("sessions", []))
    with np.load(ANOMALY, allow_pickle=False) as z:
        assert set(z.files) == {"meta", "center", "scale", "mean", "components", "inv_var", "res_med", "maha_med",
                                "calib"}                                     # model parameters only, no rows
        assert np.all(np.diff(z["calib"]) >= 0)                            # scores sorted: no time order left


@pytest.fixture(scope="module")
def sim_dir(tmp_path_factory):
    from tools.ml import simulate as sim

    d = tmp_path_factory.mktemp("sim")
    s = sim.make_session(sim.Room.load(CONFIG), 1, seed=321, minutes=1.0, t0=T0)
    sim.write_raw(s["raw"], d / "sim-000.jsonl")
    sim.write_labels(s["labels"], d / "sim-000.labels.jsonl")
    sim.write_raw(s["empty"], d / "sim-000.empty.jsonl")
    return d


def test_predicts_on_a_window(model, sim_dir):
    from tools.ml import build_dataset as bd

    data = bd.build(bd.sim_sessions(sim_dir), None, links=list(_cfg()["links"]), stride_s=1.0)
    out = model.predict(data["X"][len(data["X"]) // 2])
    for d in DECISIONS:
        label, p = out[d]
        assert isinstance(label, str) and 0.0 <= p <= 1.0


def _replay(cfg: dict, enable_ml: bool, sim_dir: pathlib.Path, tmp: pathlib.Path):
    from bvl.sensing import SensingEngine
    from bvl.sensing.synth import drive
    from tools.ml.build_dataset import load_raw

    events = []
    tmp.mkdir(parents=True, exist_ok=True)
    eng = SensingEngine(cfg, lambda ev: events.append(dict(ev)), calibration_path=tmp / "calibration.json",
                        enable_ml=enable_ml, ml_root=tmp)
    zones = []

    class Probe:
        def tick(self, now):
            eng.tick(now)
            zones.append(eng.confirmed_zone)

        def on_record(self, rec, ts):
            eng.on_record(rec, ts)

    eng.begin_calibrate_empty(30)
    drive(Probe(), load_raw(sim_dir / "sim-000.empty.jsonl"))
    drive(Probe(), load_raw(sim_dir / "sim-000.jsonl"))
    doors = [(e["type"], (e.get("data") or {}).get("direction")) for e in events if e["type"] == "door.cross"]
    return eng, doors, zones


def test_engine_unadopted_zone_leaves_the_rule_zone_unchanged(model, sim_dir, tmp_path):
    before = {p.name: p.stat().st_mtime_ns for p in SHIPPED.parent.iterdir()}
    cfg = copy.deepcopy(_cfg())
    cfg["sensing"]["ml"]["model"] = str(SHIPPED)
    eng_ml, doors_ml, zones_ml = _replay(cfg, True, sim_dir, tmp_path / "ml")
    _, doors_rules, zones_rules = _replay(copy.deepcopy(_cfg()), False, sim_dir, tmp_path / "rules")

    frag = eng_ml.state_fragment()["ml"]
    assert frag["error"] is None and frag["baseline"] == "live"
    for d in DECISIONS:
        assert frag[d]["adopted"] is model.adopted[d]
        assert frag[d]["used"] is (cfg["sensing"]["ml"]["mode"] == "auto" and model.adopted[d] and d != "count")
    if not model.adopted["zone"]:
        assert zones_ml == zones_rules                       # the confirmed zone at every tick is the rules'
    assert doors_ml == doors_rules                           # door crossings never depend on ML
    assert json.loads((tmp_path / "ml" / "data" / "ml" / "empty_baseline.json").read_text())["names"]
    assert {p.name: p.stat().st_mtime_ns for p in SHIPPED.parent.iterdir()} == before


def test_eval_model_scores_the_real_model(sim_dir, tmp_path):
    from tools.ml import eval_model

    js = tmp_path / "e.json"
    assert eval_model.main(["--model", str(SHIPPED), "--sim-dir", str(sim_dir), "--json", str(js),
                            "--out", str(tmp_path / "e.md"), "--no-rules"]) == 0
    res = json.loads(js.read_text(encoding="utf-8"))
    assert res["model_source"] == "real" and res["rules"] is None
    assert res["ml"]["presence"]["n"] > 0
