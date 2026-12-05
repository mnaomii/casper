import asyncio
import json

import pytest

from bvl.ingest.recorder import sidecar_path
from bvl.ingest.replay_source import ReplaySource


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def clock(self):
        return self.now

    async def sleep(self, d):
        self.sleeps.append(d)
        self.now += d


def write_rec(path, ts, bad_line=False):
    rows = [json.dumps({"t": t, "port": "COM5", "line": f"LOG,0,I,{i}"}) for i, t in enumerate(ts)]
    if bad_line:
        rows.insert(1, "{not json")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def play(path, speed=1.0, **kw):
    ft = FakeTime()
    got = []
    src = ReplaySource(path, lambda ts, port, line: got.append((ts, port, line)), speed=speed,
                       clock=ft.clock, sleep=ft.sleep, wall=lambda: 5000.0, **kw)
    n = asyncio.run(src.run())
    return n, got, ft, src


@pytest.mark.parametrize("speed,total", [(1.0, 2.0), (2.0, 1.0)])
def test_pacing(tmp_path, speed, total):
    n, got, ft, src = play(write_rec(tmp_path / "r.jsonl", [10.0, 10.5, 12.0]), speed)
    assert n == 3
    assert sum(ft.sleeps) == pytest.approx(total, abs=0.01)
    assert src.done
    assert [g[2] for g in got] == ["LOG,0,I,0", "LOG,0,I,1", "LOG,0,I,2"]
    assert all(g[0] == 5000.0 for g in got)        # wall time, never the recorded t
    assert all(g[1] == "COM5" for g in got)


def test_no_wait(tmp_path):
    n, _, ft, _ = play(write_rec(tmp_path / "r.jsonl", [10.0, 10.5, 12.0]), 0)
    assert n == 3 and ft.sleeps == []


def test_stop_midway(tmp_path):
    path = write_rec(tmp_path / "r.jsonl", [0.0, 1.0, 2.0, 3.0])
    ft = FakeTime()
    got = []
    src = None

    def on_line(ts, port, line):
        got.append(line)
        if len(got) == 2:
            src.stop()

    src = ReplaySource(path, on_line, clock=ft.clock, sleep=ft.sleep)
    assert asyncio.run(src.run()) == 2
    assert src.done


def test_bad_line_skipped(tmp_path):
    n, got, _, _ = play(write_rec(tmp_path / "r.jsonl", [0.0, 0.1], bad_line=True), 0)
    assert n == 2


def test_loop_twice(tmp_path):
    path = write_rec(tmp_path / "r.jsonl", [0.0, 0.5, 1.0])
    ft = FakeTime()
    got = []
    src = None

    def on_line(ts, port, line):
        got.append(line)
        if len(got) == 6:
            src.stop()

    src = ReplaySource(path, on_line, loop=True, clock=ft.clock, sleep=ft.sleep)
    assert asyncio.run(src.run()) == 6
    assert got[:3] == got[3:]


def test_calibration_loader(tmp_path):
    path = write_rec(tmp_path / "r.jsonl", [0.0])
    sidecar_path(path).write_text("{}", encoding="utf-8")
    calls = []
    play(path, 0, calibration_loader=calls.append)
    assert calls == [sidecar_path(path)]
    other = write_rec(tmp_path / "o.jsonl", [0.0])
    calls.clear()
    play(other, 0, calibration_loader=calls.append)
    assert calls == []
