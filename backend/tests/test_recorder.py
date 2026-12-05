import json
import logging

from bvl.core.recorder import Recorder, verify_file

DAY = 86400


def test_write_flush_roundtrip(tmp_path):
    r = Recorder(tmp_path / "new" / "data")  # missing dir is created
    evs = [{"id": str(i), "ts": 1_700_000_000.0, "title": "é"} for i in range(3)]
    for e in evs:
        r.write(e)
    r.flush()
    lines = r.path_for(1_700_000_000.0).read_text(encoding="utf-8").splitlines()
    assert [json.loads(x) for x in lines] == evs


def test_two_dates_two_files(tmp_path):
    r = Recorder(tmp_path)
    r.write({"ts": 1_700_000_000.0})
    r.write({"ts": 1_700_000_000.0 + DAY})
    r.flush()
    assert len(list(tmp_path.glob("events-*.jsonl"))) == 2


def test_write_after_close_ok(tmp_path):
    r = Recorder(tmp_path)
    r.write({"ts": 1.0})
    r.close()
    r.write({"ts": 2.0})
    r.flush()
    assert len(r.path_for(1.0).read_text().splitlines()) == 1


def test_unwritable_logs(tmp_path, caplog):
    blocker = tmp_path / "f"
    blocker.write_text("x")
    with caplog.at_level(logging.ERROR, logger="bvl"):
        r = Recorder(blocker / "sub")  # parent is a file
        r.write({"ts": 1.0})
        r.flush()
    assert "recorder" in caplog.text


def _chain(tmp_path, n=5):
    r = Recorder(tmp_path, chain=True)
    for i in range(n):
        r.write({"id": str(i), "ts": 1_700_000_000.0, "title": f"t{i}"})
    r.flush()
    return r, r.path_for(1_700_000_000.0)


def test_chain_ok_and_restart(tmp_path):
    _, p = _chain(tmp_path)
    assert verify_file(p) == {"ok": True, "checked": 5, "first_bad_line": None}
    assert json.loads(p.read_text().splitlines()[0])["prev_hash"] == "0" * 64
    r2 = Recorder(tmp_path, chain=True)
    r2.write({"id": "x", "ts": 1_700_000_000.0})
    r2.flush()
    assert verify_file(p)["ok"] and verify_file(p)["checked"] == 6


def test_chain_detects_tamper_delete_reorder(tmp_path):
    _, p = _chain(tmp_path)
    good = p.read_text(encoding="utf-8").splitlines()

    def check(lines):
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return verify_file(p)["first_bad_line"]

    assert check([*good[:2], good[2].replace("t2", "t9"), *good[3:]]) == 3
    assert check([*good[:1], *good[2:]]) == 2
    assert check([good[0], good[2], good[1], *good[3:]]) == 2
    assert check([*good[:2], good[2].replace('"hash":"', '"hash":"0'), *good[3:]]) == 3


def test_non_chain_unaffected(tmp_path):
    r = Recorder(tmp_path)
    r.write({"ts": 1.0, "a": 1})
    r.flush()
    assert "hash" not in r.path_for(1.0).read_text()
