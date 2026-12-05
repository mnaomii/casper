import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "replay_regression.py"
_s = importlib.util.spec_from_file_location("replay_regression", _p)
rr = importlib.util.module_from_spec(_s)
_s.loader.exec_module(rr)

A = {"type": "zone.enter", "zone": "z1", "direction": None}
B = {"type": "door.cross", "zone": "z1", "direction": "in"}
C = {"type": "zone.exit", "zone": "z1", "direction": None}


def test_equal():
    assert rr.compare([A, B], [A, B]) == []


def test_extra_event():
    assert rr.compare([A, B], [A, B, C]) == ["expected 2 events got 3, first difference at index 2"]


def test_different_order():
    assert rr.compare([A, B, C], [A, C, B]) == ["expected 3 events got 3, first difference at index 1"]


def test_extract_filters_and_ignores_timestamps():
    evs = [{"type": "zone.enter", "zone": "z1", "ts": 1}, {"type": "auth.login", "ts": 2},
           {"type": "door.cross", "zone": "z1", "data": {"direction": "in"}, "ts": 3}]
    assert rr.extract(evs) == [A, B]


def test_no_recordings(tmp_path, capsys):
    assert rr.main(["--dir", str(tmp_path)]) == 0
    assert "no recordings with expected files" in capsys.readouterr().out


def test_update_then_ok(tmp_path, monkeypatch, capsys):
    (tmp_path / "s.jsonl").write_text("")
    monkeypatch.setattr(rr, "call", lambda *a: {})
    monkeypatch.setattr(rr, "run_one", lambda *a: [A, B])
    assert rr.main(["--dir", str(tmp_path), "--update"]) == 0
    assert rr.main(["--dir", str(tmp_path)]) == 0
    assert "OK s" in capsys.readouterr().out
    monkeypatch.setattr(rr, "run_one", lambda *a: [A])
    assert rr.main(["--dir", str(tmp_path)]) == 1
    assert "FAIL s: expected 2 events got 1, first difference at index 1" in capsys.readouterr().out
