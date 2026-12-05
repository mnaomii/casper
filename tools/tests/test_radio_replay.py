import json

import pytest

import radio_replay as rr


def test_load_recording(tmp_path):
    p = tmp_path / "r.jsonl"
    rows = [
        {"t": 3.0, "port": "COM5", "line": "MGMTSUM,1,5,2,0,0"},
        {"t": 1.0, "port": "COM5", "line": "CSI,1,2,3"},
        {"t": 2.5, "port": "COM5", "line": "MGMT,1,1,DEAUTH,-50,a,b,c,7"},
        {"t": 0.5, "port": "COM5", "line": "HB,1,2"},
        {"t": 2.0, "port": "COM5", "line": "MGMT,1,0,DEAUTH,-50,a,b,c,6"},
    ]
    text = "\n".join(json.dumps(r) for r in rows[:3]) + "\n\n{broken json\n" + "\n".join(json.dumps(r) for r in rows[3:]) + "\n"
    p.write_text(text, encoding="utf-8")
    out = rr.load_recording(str(p))
    assert [t for t, _ in out] == [2.0, 2.5, 3.0]
    assert len(out) == 3


def test_synthetic_lines():
    items = rr.synthetic_lines()
    assert len(items) == 62
    assert items[1] == (0.0, "MGMT,1,1000000,DEAUTH,-50,ff:ff:ff:ff:ff:ff,02:00:00:00:00:02,02:00:00:00:00:02,7")
    offs = [t for t, _ in items]
    assert offs == sorted(offs)
    assert all(line.startswith(("LOG,", "MGMT,", "MGMTSUM,")) for _, line in items)


class Resp:
    def __init__(self, n):
        self.n = n

    def json(self):
        return {"accepted": self.n}


def test_run_batches_and_speed():
    items = rr.synthetic_lines()[:25]
    calls = []

    def post(url, headers, json, timeout):
        calls.append((url, json))
        return Resp(len(json["lines"]))

    s1, s2 = [], []
    total = rr.run(items, "http://x", "tok", 1.0, 10, post=post, sleep=s1.append)
    assert total == 25
    assert [len(p["lines"]) for _, p in calls] == [10, 10, 5]
    assert all(p["origin"] == "replay" for _, p in calls)
    assert all(u == "http://x/api/ingest/lines" for u, _ in calls)
    rr.run(items, "http://x", "tok", 2.0, 10, post=post, sleep=s2.append)
    assert sum(s2) == pytest.approx(sum(s1) / 2, abs=1e-6)
    assert sum(s1) > 0


def test_run_dry_run_no_post(capsys):
    def post(*a, **k):
        raise AssertionError("must not post")

    rr.run(rr.synthetic_lines()[:5], "http://x", None, 1.0, 10, post=post, sleep=lambda s: None, dry_run=True)
    assert len(capsys.readouterr().out.splitlines()) == 5


def test_post_lines():
    seen = []

    def fake(url, **kw):
        seen.append((url, kw))
        return Resp(1)

    assert rr.post_lines("http://x", "abc", ["L"], post=fake) == 1
    assert len(seen) == 1
    url, kw = seen[0]
    assert url == "http://x/api/ingest/lines"
    assert kw["headers"] == {"Authorization": "Bearer abc"}
    assert kw["json"] == {"lines": ["L"], "origin": "replay"}


def test_main(capsys):
    assert rr.main(["--synthetic", "--dry-run"]) == 0
    assert "SYNTHETIC replay" in capsys.readouterr().out
    assert rr.main([]) == 2


def test_run_splits_on_time_gap():
    items = [(0.0, "LOG,1,I,a"), (0.1, "LOG,1,I,b"), (60.0, "LOG,1,I,c")]
    calls, sleeps = [], []

    def post(url, headers, json, timeout):
        calls.append(json)
        return Resp(len(json["lines"]))

    assert rr.run(items, "http://x", "t", 2.0, 10, post=post, sleep=sleeps.append) == 3
    assert [len(c["lines"]) for c in calls] == [2, 1]
    assert sleeps == [pytest.approx(30.0)]
