import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))  # noqa: E401,E702

import json  # noqa: E402
import subprocess  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402

from tools import replay  # noqa: E402

ROWS = [{"t": t, "port": "COM5", "line": f"LOG,0,I,{i}"} for i, t in enumerate([0.0, 0.05, 0.3, 0.31])]


def write_rec(path):
    path.write_text("\n".join(json.dumps(r) for r in ROWS) + "\n", encoding="utf-8")
    return path


def test_make_batches():
    b = replay.make_batches(ROWS, 1.0, 200)
    assert [d for d, _ in b] == [0.0, pytest.approx(0.3)]
    assert [len(lines) for _, lines in b] == [2, 2]
    b2 = replay.make_batches(ROWS, 2.0, 200)
    assert [d for d, _ in b2] == [0.0, pytest.approx(0.15)]


def test_post_batch():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"accepted": 2})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    replay.post_batch(client, "http://x:8000/", "tok", ["a", "b"])
    assert seen["path"] == "/api/ingest/lines"
    assert seen["auth"] == "Bearer tok"
    assert seen["body"] == {"lines": ["a", "b"], "origin": "replay"}


def test_token_order(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("BVL_SALT=x\nBVL_TOKEN=fromfile\n", encoding="utf-8")
    assert replay.resolve_token("arg", {"BVL_TOKEN": "env"}, env_file) == "arg"
    assert replay.resolve_token(None, {"BVL_TOKEN": "env"}, env_file) == "env"
    assert replay.resolve_token(None, {}, env_file) == "fromfile"
    assert replay.resolve_token(None, {}, tmp_path / "missing") is None


def _no_request(request):
    raise AssertionError("dry run must not send anything")


def test_dry_run_posts_nothing(tmp_path, capsys):
    client = httpx.Client(transport=httpx.MockTransport(_no_request))
    assert replay.main([str(write_rec(tmp_path / "r.jsonl")), "--dry-run"], client=client) == 0
    assert "2 batches" in capsys.readouterr().out


def test_http_error_exit_code(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    code = replay.main([str(write_rec(tmp_path / "r.jsonl")), "--token", "t", "--speed", "0"],
                       client=client, sleep=lambda s: None)
    assert code == 1


def test_full_run(tmp_path):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"accepted": len(bodies[-1]["lines"])})

    sleeps = []
    client = httpx.Client(transport=httpx.MockTransport(handler))
    code = replay.main([str(write_rec(tmp_path / "r.jsonl")), "--token", "t"], client=client,
                       sleep=sleeps.append, clock=lambda: 0.0)
    assert code == 0
    assert [len(b["lines"]) for b in bodies] == [2, 2]
    assert sleeps == [pytest.approx(0.3)]


def test_install_calibration(tmp_path):
    rec = write_rec(tmp_path / "r.jsonl")
    assert replay.install_calibration(rec, tmp_path / "data" / "cal.json") is None
    (tmp_path / "r.jsonl.calibration.json").write_text('{"version": 1}', encoding="utf-8")
    target = replay.install_calibration(rec, tmp_path / "data" / "cal.json")
    assert target.read_text(encoding="utf-8") == '{"version": 1}'


def test_help():
    tool = pathlib.Path(__file__).resolve().parents[1] / "replay.py"
    res = subprocess.run([sys.executable, str(tool), "--help"], capture_output=True, text=True)
    assert res.returncode == 0
