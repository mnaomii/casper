import json

from bvl.ingest.parser import CsiRecord, parse_line
from bvl.sensing import synth
from bvl.sensing.synth import SCENARIOS, Segment, drive, synth_lines, write_jsonl


def test_line_count_and_parse():
    lines = synth_lines([], 2.0)
    csi = [line for _, line in lines if line.startswith("CSI,")]
    hb = [line for _, line in lines if line.startswith("HB,")]
    assert 1100 <= len(csi) <= 1300
    assert len(hb) == 8
    for line in csi:
        rec = parse_line(line)
        assert isinstance(rec, CsiRecord)
        assert rec.len == 128
        assert len(rec.hex) == 256
    for line in hb:
        assert parse_line(line) is not None


def test_sorted_by_time():
    times = [t for t, _ in synth_lines([Segment(0.5, 1.5, "desk")], 2.0)]
    assert times == sorted(times)


def test_deterministic():
    a = synth_lines([Segment(0.5, 1.5, "desk")], 1.0, seed=3)
    b = synth_lines([Segment(0.5, 1.5, "desk")], 1.0, seed=3)
    c = synth_lines([Segment(0.5, 1.5, "desk")], 1.0, seed=4)
    assert a == b
    assert a != c


def test_mute():
    start = 1000.0
    lines = synth_lines([], 2.0, start_ts=start, mute={2: (0.0, 1.0)})
    for t, line in lines:
        rec = parse_line(line)
        if t - start < 1.0:
            assert rec.node != 2
            assert getattr(rec, "src", None) != 2
    assert any(parse_line(line).node == 2 for t, line in lines if t - start >= 1.0)


def test_motion_changes_amplitude_variance():
    import numpy as np

    from bvl.sensing.synth import _USEFUL_POS

    def amp_std(segments):
        vals = []
        for _, line in synth_lines(segments, 1.0, nodes=(0, 1)):
            rec = parse_line(line)
            if isinstance(rec, CsiRecord) and rec.src == 0:   # one directed stream
                b = np.frombuffer(bytes.fromhex(rec.hex), dtype=np.int8).astype(float)
                amp = np.hypot(b[2 * _USEFUL_POS], b[2 * _USEFUL_POS + 1])
                vals.append(amp / amp.mean())
        return float(np.std(np.array(vals), axis=0).mean())

    assert amp_std([Segment(0, 1, "desk")]) > 3 * amp_std([])


class _DummyEngine:
    def __init__(self):
        self.ticks = []
        self.records = []

    def tick(self, now):
        self.ticks.append(now)

    def on_record(self, rec, recv_ts):
        self.records.append((rec, recv_ts))


def test_drive_ticks_and_records():
    lines = synth_lines([], 2.0)
    eng = _DummyEngine()
    last = drive(eng, lines)
    assert 19 <= len(eng.ticks) <= 21
    assert last == eng.ticks[-1]
    assert len(eng.records) == len(lines)
    diffs = [b - a for a, b in zip(eng.ticks, eng.ticks[1:])]
    assert all(abs(d - 0.1) < 1e-9 for d in diffs)


def test_drive_until():
    lines = synth_lines([], 1.0)
    eng = _DummyEngine()
    drive(eng, lines, until=lines[0][0] + 3.0)
    assert 30 <= len(eng.ticks) <= 31


def test_scenarios_defined():
    for name in ("empty", "in", "in_out", "zone_desk", "zone_door", "zone_workbench", "zone_rack",
                 "tailgate_gap", "tailgate_merge"):
        segments, duration = SCENARIOS[name]
        assert duration > 0
        for seg in segments:
            assert seg.pattern in synth.PATTERNS


def test_write_jsonl(tmp_path):
    path = tmp_path / "sub" / "x.jsonl"
    write_jsonl(synth_lines([], 0.1), path)
    first = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert set(first) == {"t", "port", "line"}
    assert first["port"] == "SYNTH"


def test_cli_deterministic(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert synth.main(["--scenario", "in", "--out", str(a)]) == 0
    assert synth.main(["--scenario", "in", "--out", str(b)]) == 0
    assert a.read_bytes() == b.read_bytes()
    json.loads(a.read_text(encoding="utf-8").splitlines()[0])
