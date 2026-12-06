"""The SIMULATED sensing model shipped in models/sim/ (the reference next to the real model in models/real/).

It was trained on tools/ml/simulate.py sessions only, so it must never be adopted: with sensing.ml mode "auto"
it is published next to the rules (state.ml) and never changes a rule decision. These tests fail when the room
layout (room.yaml links) changes without a regenerated model, or when the file stops loading with the pinned
backend/requirements.txt versions.
"""

import copy
import json
import pathlib
import sys

import pytest
import yaml

pytest.importorskip("sklearn")

ROOT = pathlib.Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl.sensing.ml.features import feature_names  # noqa: E402
from bvl.sensing.ml.model import DECISIONS, SensingModel  # noqa: E402
from bvl.sensing.ml.live import ml_config  # noqa: E402

CONFIG = ROOT / "config" / "room.yaml"
SHIPPED_REL = "models/sim/sensing_model.joblib"
SHIPPED = ROOT / SHIPPED_REL
ANOMALY = ROOT / "models" / "sim" / "anomaly_model.npz"
T0 = 1_800_000_000.0


def _cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def model() -> SensingModel:
    links = list(_cfg()["links"])
    m = SensingModel.load(SHIPPED, feature_names(links))
    assert m is not None, ("models/sim/sensing_model.joblib does not load for the current room.yaml links: "
                           "regenerate it (see the PR that shipped it) after a layout change")
    return m


def test_room_yaml_keeps_runtime_writes_out_of_models():
    ml = ml_config(_cfg().get("sensing"))
    assert str(ml["model"]).startswith("models/")         # a tracked model: the real one, this one as reference
    assert ml["mode"] in ("shadow", "auto")
    assert not str(ml["baseline"]).startswith("models/"), "runtime writes (live empty baseline) belong in data/"
    assert not str(_cfg()["ml_intruder"].get("anomaly_baseline", "")).startswith("models/")


def test_shipped_files_are_small():
    total = sum(p.stat().st_size for p in SHIPPED.parent.iterdir() if p.is_file())
    assert total < 1_500_000


def test_features_match_current_links(model):
    assert model.feature_names == feature_names(list(_cfg()["links"]))
    assert set(model.models) == set(DECISIONS)
    assert model.baseline is not None and list(model.baseline["names"]) == model.feature_names


def test_never_adopted_and_marked_simulated(model):
    assert model.adopted == {d: False for d in DECISIONS}
    assert all(v is False for v in model.bundle["adopted"].values())
    meta = model.bundle["meta"]
    assert meta["source"] == "simulated"
    assert meta["links"] == list(_cfg()["links"])
    assert set(meta["seeds"]) >= {"pretrain", "finetune", "test"}
    assert len({meta["seeds"][k] for k in ("pretrain", "finetune", "test")}) == 3   # disjoint session sets


def test_anomaly_model_loads_for_current_links():
    from bvl.sensing.ml.anomaly import AnomalyModel

    assert AnomalyModel.load(ANOMALY, feature_names(list(_cfg()["links"]))) is not None


@pytest.fixture(scope="module")
def sim_dir(tmp_path_factory):
    from tools.ml import simulate as sim

    d = tmp_path_factory.mktemp("sim")
    room = sim.Room.load(CONFIG)
    s = sim.make_session(room, 1, seed=123, minutes=1.0, t0=T0)          # a "tour": walks through the zones
    sim.write_raw(s["raw"], d / "sim-000.jsonl")
    sim.write_labels(s["labels"], d / "sim-000.labels.jsonl")
    sim.write_raw(s["empty"], d / "sim-000.empty.jsonl")
    return d


def test_predicts_on_a_simulated_window(model, sim_dir):
    from tools.ml import build_dataset as bd

    data = bd.build(bd.sim_sessions(sim_dir), None, links=list(_cfg()["links"]), stride_s=1.0)
    assert len(data["X"]) > 10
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

    class Probe:
        def __init__(self):
            self.zones = []

        def tick(self, now):
            eng.tick(now)
            self.zones.append(eng.confirmed_zone)

        def on_record(self, rec, ts):
            eng.on_record(rec, ts)

    probe = Probe()
    eng.begin_calibrate_empty(30)
    drive(probe, load_raw(sim_dir / "sim-000.empty.jsonl"))
    assert any(e["type"] == "sensing.calibrated" for e in events)
    drive(probe, load_raw(sim_dir / "sim-000.jsonl"))
    keep = [(e["type"], e.get("zone"), (e.get("data") or {}).get("direction")) for e in events
            if e["type"] in ("zone.enter", "zone.exit", "door.cross", "zone.presumed")]
    return eng, keep, probe.zones


def test_engine_publishes_ml_but_rules_decide(sim_dir, tmp_path):
    """The shipped config through the real engine: state.ml is filled, every rule decision is unchanged."""
    before = {p.name: p.stat().st_mtime_ns for p in SHIPPED.parent.iterdir()}
    cfg = copy.deepcopy(_cfg())
    cfg["sensing"]["ml"]["model"] = str(SHIPPED)          # absolute: the engine root is the temp dir
    eng_ml, ev_ml, zones_ml = _replay(cfg, True, sim_dir, tmp_path / "ml")
    eng_rules, ev_rules, zones_rules = _replay(copy.deepcopy(_cfg()), False, sim_dir, tmp_path / "rules")

    frag = eng_ml.state_fragment()["ml"]
    assert frag["error"] is None and frag["baseline"] == "live"
    for d in DECISIONS:
        assert frag[d]["adopted"] is False and frag[d]["used"] is False
        assert frag[d]["label"] is not None and 0.0 <= frag[d]["p"] <= 1.0
    assert ev_ml == ev_rules and zones_ml == zones_rules
    assert any(t == "zone.enter" for t, _, _ in ev_rules), "the session should exercise the zone rules"
    # the live empty baseline went to data/ under the engine root, never next to the shipped model
    assert json.loads((tmp_path / "ml" / "data" / "ml" / "empty_baseline.json").read_text())["names"]
    assert {p.name: p.stat().st_mtime_ns for p in SHIPPED.parent.iterdir()} == before


def test_eval_model_cli_scores_ml_and_rules(sim_dir, tmp_path):
    from tools.ml import eval_model

    js, md = tmp_path / "e.json", tmp_path / "e.md"
    assert eval_model.main(["--model", str(SHIPPED), "--sim-dir", str(sim_dir), "--json", str(js),
                            "--out", str(md)]) == 0
    res = json.loads(js.read_text(encoding="utf-8"))
    assert res["model_source"] == "simulated" and not any(res["model_adopted"].values())
    for d in DECISIONS:
        assert res["ml"][d]["n"] > 0 and res["ml"][d]["macro_f1"] is not None
        assert res["rules"][d]["n"] > 0
    assert res["ml"]["presence"]["n"] == res["rules"]["presence"]["n"]      # same rows on both sides
    assert "| presence |" in md.read_text(encoding="utf-8")


def test_eval_model_refuses_a_model_for_other_links(tmp_path, sim_dir):
    from tools.ml import eval_model

    cfg = _cfg()
    cfg["links"] = ["0-1", "2-3"]
    other = tmp_path / "room.yaml"
    other.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    with pytest.raises(SystemExit):
        eval_model.run(SHIPPED, None, [], other, rules=False)
