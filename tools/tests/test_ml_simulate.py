"""Room simulator for the ML models (card ML1, #367)."""

import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ml import simulate as sim  # noqa: E402
from tools.ml import build_dataset as bd  # noqa: E402

from bvl.ingest.csi_decode import decode_csi  # noqa: E402
from bvl.ingest.parser import CsiRecord, HbRecord, parse_line  # noqa: E402

CONFIG = ROOT / "config" / "room.yaml"
ROOM = sim.Room.load(CONFIG)
T0 = 1_800_000_000.0
ALLOWED = {"empty", "count1", "count2plus", "still_on", "still_off", *sim.ZONES}


@pytest.fixture(scope="module")
def tour():
    return sim.make_session(ROOM, 1, seed=7, minutes=1.5, t0=T0)          # SESSION_KINDS[1] == "tour"


@pytest.fixture(scope="module")
def two():
    return sim.make_session(ROOM, 3, seed=7, minutes=1.5, t0=T0)          # "two"


def test_room_from_config():
    assert ROOM.links == ["0-1", "2-3", "0-3", "0-2", "1-3"]
    assert ROOM.nodes[1]["kind"] == "ext" and ROOM.nodes[2]["kind"] == "ext"
    # 0-3 is ESP32 <-> ESP32 (two directions); the 4 ext links have one direction each, received by a board
    assert sorted(ROOM.streams()) == sorted([(0, 3), (3, 0), (1, 0), (1, 3), (2, 0), (2, 3)])


def test_lines_parse_and_decode(tour):
    chips = {}
    n_csi = 0
    for _, line in tour["raw"]:
        rec = parse_line(line)
        assert rec is not None, line[:60]
        if isinstance(rec, HbRecord):
            chips[rec.node] = rec.chip
        elif isinstance(rec, CsiRecord):
            assert rec.node in chips, "an HB with the chip comes before the first CSI of a node"
            amps = decode_csi(rec.hex, rec.first_word_invalid, chip=chips[rec.node])
            assert amps is not None and amps.shape == (52,) and float(amps.mean()) > 5
            n_csi += 1
    assert chips == {0: "esp32c6", 3: "esp32"}
    assert n_csi > 1000


def test_raw_lines_sorted_and_within_session(tour):
    ts = [t for t, _ in tour["raw"]]
    assert ts == sorted(ts)
    assert ts[0] >= T0 - 0.01 and ts[-1] <= T0 + 90.0


def test_ext_link_rates(tour):
    per_stream = {}
    for _, line in tour["raw"]:
        rec = parse_line(line)
        if isinstance(rec, CsiRecord):
            per_stream[(rec.src, rec.node)] = per_stream.get((rec.src, rec.node), 0) + 1
    for (src, rx), n in per_stream.items():
        rate = n / 90.0
        if 1 in (src, rx) or 2 in (src, rx):
            assert 0.5 <= rate <= 7.5, (src, rx, rate)
        else:
            assert 25 <= rate <= 42, (src, rx, rate)


def test_labels_cover_session_and_are_known(tour, two):
    for s in (tour, two):
        labels = s["labels"]
        assert labels[0]["t"] == pytest.approx(T0) and labels[0]["label"] == "empty"
        assert all(item["label"] in ALLOWED for item in labels)
        assert [x["t"] for x in labels] == sorted(x["t"] for x in labels)
    assert any(x["label"] == "count2plus" for x in two["labels"])
    assert any(x["label"] in sim.ZONES for x in tour["labels"])


def test_empty_session_is_only_empty():
    s = sim.make_session(ROOM, 0, seed=7, minutes=0.5, t0=T0)              # "empty"
    assert s["kind"] == "empty"
    assert [x["label"] for x in s["labels"]] == ["empty"]


def test_same_seed_same_output_other_seed_differs():
    a = sim.make_session(ROOM, 1, seed=3, minutes=0.3, t0=T0)
    b = sim.make_session(ROOM, 1, seed=3, minutes=0.3, t0=T0)
    c = sim.make_session(ROOM, 1, seed=4, minutes=0.3, t0=T0)
    assert a["raw"] == b["raw"] and a["labels"] == b["labels"] and a["empty"] == b["empty"]
    assert a["raw"] != c["raw"]


def _stream_std(person_plan, seconds, seed=0):
    rng = np.random.default_rng(seed)
    person = sim.Person(person_plan, speed=0.8, micro_hz=0.25, micro_m=0.005)
    t, pos, still = sim.simulate_people(ROOM, [person], seconds, rng)
    sm = [m for m in sim._stream_models(ROOM, rng) if (m.src, m.rx) == (0, 3)][0]
    ts, h, _ = sim.stream_csi(ROOM, sm, 2437e6, t, pos, seconds, rng)
    amp = np.abs(h) / np.abs(h).mean(axis=1, keepdims=True)
    return ts, amp, still[0], t


def test_still_person_disturbs_less_than_walking():
    plan = [("enter",), ("walk", "door", 15.0), ("still", 15.0)]
    ts, amp, still, t = _stream_std(plan, 35.0)
    still_at = np.interp(ts, t, still.astype(float)) > 0.5
    walk_win = amp[(ts > 6) & (ts < 14) & ~still_at]
    still_win = amp[(ts > 22) & (ts < 30) & still_at]
    assert len(walk_win) > 100 and len(still_win) > 100
    assert walk_win.std(axis=0).mean() > 3 * still_win.std(axis=0).mean()


def test_build_dataset_on_simulated_session(tmp_path, tour):
    raw, labels, empty = tmp_path / "sim-001.jsonl", tmp_path / "sim-001.labels.jsonl", tmp_path / "sim-001.empty.jsonl"
    sim.write_raw(tour["raw"], raw)
    sim.write_labels(tour["labels"], labels)
    sim.write_raw(tour["empty"], empty)
    data = bd.build([(str(raw), str(labels))], str(empty), links=ROOM.links, stride_s=0.2)
    assert len(data["t"]) > 200 and np.isfinite(data["X"]).all()
    assert set(np.unique(data["y_presence"])) == {0, 1}
    i = list(data["feature_names"]).index("0-3:score")
    assert np.median(data["X"][data["y_presence"] == 1, i]) > np.median(data["X"][data["y_presence"] == 0, i]) + 2


def test_replays_through_real_engine(tmp_path, tour):
    from tools.eval import evaluate as ev

    raw, empty = tmp_path / "s.jsonl", tmp_path / "s.empty.jsonl"
    sim.write_raw(tour["raw"], raw)
    sim.write_raw(tour["empty"], empty)
    events, ticks = ev.run_offline(raw, CONFIG, empty_path=empty)
    assert len(ticks) > 500
    assert any(e.get("type") == "zone.enter" for _, e in events)


def test_cli_writes_three_files_per_session(tmp_path, capsys):
    rc = sim.main(["--out", str(tmp_path), "--sessions", "2", "--minutes", "0.2", "--config", str(CONFIG)])
    assert rc == 0
    for i in range(2):
        for suffix in (".jsonl", ".labels.jsonl", ".empty.jsonl"):
            assert (tmp_path / f"sim-{i:03d}{suffix}").exists()
    first = json.loads((tmp_path / "sim-000.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert set(first) == {"t", "port", "line"}
    assert "synthetic" in capsys.readouterr().out
