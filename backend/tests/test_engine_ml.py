"""ML5 (#371): presence / zone / count models inside the sensing engine."""
import asyncio
import copy
import json
import shutil
import time
from pathlib import Path

import numpy as np
import pytest
import yaml

from bvl.sensing import SensingEngine
from bvl.sensing.ml.features import feature_names
from bvl.sensing.ml.live import LiveML, build_live_ml, ml_config
from bvl.sensing.ml.model import SensingModel
from bvl.sensing.synth import SCENARIOS, drive, synth_lines

ROOM = Path(__file__).resolve().parent / "fixtures" / "room_square.yaml"   # square layout (A1.14); config/room.yaml is the diamond
REAL_ROOM = Path(__file__).resolve().parents[2] / "config" / "room.yaml"


def room(mode=None):
    with ROOM.open(encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg = copy.deepcopy(cfg)
    if mode is None:
        cfg.setdefault("sensing", {}).pop("ml", None)
    else:
        cfg["sensing"]["ml"] = {"mode": mode}
    return cfg


class StubModel:
    """Stands in for SensingModel: fixed predictions, chosen adoption."""

    def __init__(self, links, adopted=(), pred=None, baseline=True, fail=False):
        self.names = feature_names(links)
        self.adopted = {d: d in adopted for d in ("presence", "zone", "count")}
        self.trained_at = "2026-12-05T20:40:00"
        n = len(self.names)
        self.baseline = {"names": self.names, "median": [0.0] * n, "scale": [1.0] * n} if baseline else None
        self.pred = pred or {"presence": ("occupied", 0.9), "zone": ("rack", 0.9), "count": ("1", 0.8)}
        self.fail = fail
        self.calls = 0

    def predict(self, x):
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        assert len(x) == len(self.names)
        return dict(self.pred)


class Rig:
    def __init__(self, folder, mode=None, model=None):
        self.events, self.now = [], None
        cfg = room(mode)
        self.engine = SensingEngine(cfg, self._emit, calibration_path=folder / "cal.json")
        if model is not None:
            self.engine.ml = LiveML(self.engine.links, ml_config(cfg["sensing"]), root=folder, model=model)

    def _emit(self, ev):
        self.events.append(dict(ev, _t=self.now))

    def tick(self, now):
        self.now = now
        self.engine.tick(now)

    def on_record(self, rec, ts):
        self.engine.on_record(rec, ts)

    def play(self, name, start=2000.0):
        segments, duration = SCENARIOS[name]
        self.last = drive(self, synth_lines(segments, duration, start_ts=start))
        return self

    def of(self, type_):
        return [e for e in self.events if e["type"] == type_]


@pytest.fixture(scope="module")
def calibration_file(tmp_path_factory):
    base = tmp_path_factory.mktemp("cal")
    rig = Rig(base)

    async def run():
        task = asyncio.create_task(rig.engine.calibrate_empty(10))
        await asyncio.sleep(0)
        drive(rig, synth_lines([], 14, start_ts=1000.0))
        await task
    asyncio.run(run())
    return base / "cal.json"


@pytest.fixture
def rig(tmp_path, calibration_file):
    def make(mode=None, model=None, sub="a"):
        folder = tmp_path / sub
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(calibration_file, folder / "cal.json")
        return Rig(folder, mode, model)
    return make


def strip(events):
    out = []
    for e in events:
        d = {k: v for k, v in e.items() if k != "data"}
        d["data"] = {k: v for k, v in (e.get("data") or {}).items() if k != "ml_count"}
        out.append(d)
    return out


# ---------------------------------------------------------------------- off / config
def test_config_modes():
    assert ml_config({})["mode"] == "off"
    assert ml_config({"ml": "shadow"})["mode"] == "shadow"
    assert ml_config({"ml": {"mode": False}})["mode"] == "off"
    assert ml_config({"ml": {"mode": "bogus"}})["mode"] == "off"
    assert build_live_ml(room(None), ["0-3"]) is None
    assert build_live_ml(room("off"), ["0-3"]) is None


def test_room_yaml_ships_auto():
    assert ml_config(yaml.safe_load(REAL_ROOM.read_text(encoding="utf-8"))["sensing"])["mode"] == "auto"


def test_offline_engine_has_no_ml_even_if_room_yaml_says_auto(tmp_path):
    eng = SensingEngine(room("auto"), lambda e: None, calibration_path=tmp_path / "cal.json")
    assert eng.ml is None and "ml" not in eng.state_fragment()


def test_no_model_file_stays_idle(tmp_path):
    eng = SensingEngine(room("auto"), lambda e: None, calibration_path=tmp_path / "cal.json", enable_ml=True,
                        ml_root=tmp_path)
    assert eng.ml is not None and eng.ml.model is None and eng.ml.fx is None
    drive(eng, synth_lines([], 3, start_ts=1000.0))
    f = eng.state_fragment()["ml"]
    assert f["mode"] == "auto" and f["presence"]["label"] is None and f["model_date"] is None
    assert not any(f[d]["used"] for d in ("presence", "zone", "count"))


def test_shadow_changes_no_event(rig):
    base = rig(None, sub="off").play("in_out")
    shadow = rig("shadow", StubModel(base.engine.links, adopted=("presence", "zone", "count")), sub="sh")
    shadow.play("in_out")
    assert strip(shadow.events) == strip(base.events) and base.events
    door = shadow.of("door.cross")[0]
    assert door["data"]["ml_count"] == "1"
    assert all("ml_count" in e["data"] for e in shadow.of("zone.enter"))
    assert all("ml_count" not in e["data"] for e in base.events)
    f = shadow.engine.state_fragment()["ml"]
    assert f["mode"] == "shadow" and f["zone"] == {"label": "rack", "p": 0.9, "used": False, "adopted": True}
    assert f["infer_ms"] is not None and f["error"] is None and f["baseline"] == "model"


# ---------------------------------------------------------------------- auto
def test_auto_adopted_zone_model_picks_the_zone(rig):
    r = rig("auto", StubModel(room()["links"], adopted=("zone",))).play("zone_desk")
    zones = {e["zone"] for e in r.of("zone.enter")}
    assert zones == {"rack"}                              # the model says rack, the templates would say desk
    f = r.engine.state_fragment()["ml"]
    assert f["zone"]["used"] and not f["presence"]["used"] and not f["count"]["used"]


def test_auto_not_adopted_zone_model_is_ignored(rig):
    base = rig(None, sub="off").play("zone_desk")
    r = rig("auto", StubModel(room()["links"], adopted=("presence",)), sub="auto").play("zone_desk")
    assert {e["zone"] for e in r.of("zone.enter")} == {e["zone"] for e in base.of("zone.enter")} == {"desk"}


def test_low_confidence_zone_is_uncertain(rig):
    m = StubModel(room()["links"], adopted=("zone",), pred={"presence": None, "zone": ("rack", 0.3), "count": None})
    r = rig("auto", m).play("zone_desk")
    assert r.of("zone.enter") == []


def test_auto_presence_clears_presumed_body(rig):
    links = room()["links"]
    occupied = rig("auto", StubModel(links, adopted=("presence",)), sub="occ").play("in")
    assert occupied.engine.state_fragment()["zones"]["desk"]["presumed"]
    m = StubModel(links, adopted=("presence",), pred={"presence": ("empty", 0.95), "zone": None, "count": None})
    empty = rig("auto", m, sub="emp").play("in")
    f = empty.engine.state_fragment()
    assert not any(z["presumed"] for z in f["zones"].values())
    assert f["occupancy"] == 1                              # the door count is not touched
    exits = [e for e in empty.of("zone.exit") if e["zone"] == "desk"]
    assert exits and exits[-1]["_t"] - [e for e in empty.of("zone.enter")][-1]["_t"] >= 0


def test_presence_clear_needs_confidence_and_time():
    m = StubModel(["0-3"], adopted=("presence",), pred={"presence": ("empty", 0.7), "zone": None, "count": None})
    live = LiveML(["0-3"], ml_config({"ml": "auto"}), model=m)
    for k in range(50):
        live.tick(1000 + k / 10)
    assert not live.room_empty(1005)
    m.pred = {"presence": ("empty", 0.9), "zone": None, "count": None}
    live.tick(1010.0)
    assert not live.room_empty(1012.9)
    live.tick(1013.0)
    assert live.room_empty(1013.0)
    shadow = LiveML(["0-3"], ml_config({"ml": "shadow"}), model=m)
    shadow.tick(1000.0)
    shadow.tick(1004.0)
    assert not shadow.room_empty(1004.0)


# ---------------------------------------------------------------------- errors, baseline, speed
def test_model_error_falls_back_to_rules(rig, caplog):
    base = rig(None, sub="off").play("zone_desk")
    bad = StubModel(room()["links"], adopted=("zone", "presence"), fail=True)
    r = rig("auto", bad, sub="bad").play("zone_desk")
    assert strip(r.events) == strip(base.events)
    f = r.engine.state_fragment()["ml"]
    assert f["error"] == "boom" and f["zone"]["label"] is None and not f["zone"]["used"]
    assert bad.calls == 1                                   # tried once, then off for the run


def test_empty_calibration_fits_and_saves_live_baseline(tmp_path):
    cfg = room("auto")
    eng = SensingEngine(cfg, lambda e: None, calibration_path=tmp_path / "cal.json")
    eng.ml = LiveML(eng.links, ml_config(cfg["sensing"]), root=tmp_path, model=StubModel(eng.links))
    assert eng.ml.baseline_source == "model"

    async def run():
        task = asyncio.create_task(eng.calibrate_empty(5))
        await asyncio.sleep(0)
        drive(eng, synth_lines([], 8, start_ts=1000.0))
        await task
    asyncio.run(run())
    assert eng.ml.baseline_source == "live"
    saved = json.loads((tmp_path / "data" / "ml" / "empty_baseline.json").read_text(encoding="utf-8"))
    assert saved["names"] == feature_names(eng.links)
    again = LiveML(eng.links, ml_config(cfg["sensing"]), root=tmp_path, model=StubModel(eng.links))
    assert again.baseline_source == "live"


def test_real_model_predicts_under_10_ms(tmp_path):
    from sklearn.neural_network import MLPClassifier

    links = room()["links"]
    names = feature_names(links)
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, len(names)))
    models = {}
    for d, k in (("presence", 2), ("zone", 4), ("count", 3)):
        models[d] = MLPClassifier((64, 32), max_iter=5, random_state=0).fit(X, rng.integers(0, k, 200))
    n = len(names)
    bundle = {"version": 1, "feature_names": names, "models": models, "adopted": {"zone": True},
              "baseline": {"names": names, "median": [0.0] * n, "scale": [1.0] * n}, "trained_at": "x"}
    path = SensingModel(bundle).save(tmp_path / "data" / "ml" / "sensing_model.joblib")
    assert path.exists()
    eng = SensingEngine(room("auto"), lambda e: None, calibration_path=tmp_path / "cal.json", enable_ml=True,
                        ml_root=tmp_path)
    assert eng.ml.model is not None and eng.ml.adopted("zone")
    from bvl.ingest.parser import parse_line

    for t, line in synth_lines([], 12, start_ts=1000.0):
        rec = parse_line(line)
        if rec is not None and getattr(rec, "node", None) in (0, 3):   # the 2-board build: ESP32s at 0 and 3 receive
            eng.on_record(rec, t)
    eng.ml.tick(1010.9)
    took = []
    for k in range(20):
        t0 = time.perf_counter()
        eng.ml.tick(1011.0 + k / 10)
        took.append(time.perf_counter() - t0)
    assert float(np.median(took)) < 0.010          # median: one busy moment on a shared CI box is not the engine
    assert eng.ml.pred["zone"] is not None and eng.ml.infer_ms < 10
