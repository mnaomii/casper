import socket
import sys
from pathlib import Path

import pytest

ATTACK = Path(__file__).resolve().parents[1] / "attack"
sys.path.insert(0, str(ATTACK))

import exfil  # noqa: E402
import sink_server  # noqa: E402


@pytest.fixture
def sink():
    s = sink_server.SinkServer(host="127.0.0.1", port=0)
    s.start()
    try:
        yield s
    finally:
        s.stop()


def test_upload_to_sink(sink, capsys):
    code = exfil.main(["--to", f"http://127.0.0.1:{sink.port}/upload", "--mb", "2", "--chunk-kb", "64"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert sink.total_bytes == 2_000_000
    assert f"[attack-sim] about to: upload 2 MB of random bytes to http://127.0.0.1:{sink.port}/upload -> 127.0.0.1" in out
    assert "[exfil] pid=" in out
    assert "[exfil] done: 2.0 MB in " in out


def test_public_target_refused(capsys, monkeypatch):
    calls = []
    monkeypatch.setattr(exfil.http.client, "HTTPConnection", lambda *a, **k: calls.append(a))
    assert exfil.main(["--to", "http://8.8.8.8:9000/upload", "--mb", "1"]) == 2
    captured = capsys.readouterr()
    assert "REFUSED" in captured.err
    assert "[exfil] pid=" not in captured.out
    assert calls == []


def test_closed_port_exit_1(capsys):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    assert exfil.main(["--to", f"http://127.0.0.1:{port}/upload", "--mb", "1"]) == 1
    assert "[exfil] connection error after 0.0 MB: " in capsys.readouterr().out


def test_sink_error_status_exit_1(sink, capsys):
    assert exfil.main(["--to", f"http://127.0.0.1:{sink.port}/elsewhere", "--mb", "1"]) == 1


def test_body_sizes():
    counter = exfil._Counter()
    pieces = list(exfil._body(1_000_000, 300_000, counter))
    assert [len(p) for p in pieces] == [300_000, 300_000, 300_000, 100_000]
    assert counter.sent == 1_000_000


def test_bad_args():
    for argv in (["--mb", "1"], ["--to", "http://127.0.0.1:1/upload", "--mb", "0"],
                 ["--to", "http://127.0.0.1:1/upload", "--chunk-kb", "-1"]):
        with pytest.raises(SystemExit) as exc:
            exfil.main(argv)
        assert exc.value.code == 2


def test_never_opens_files():
    assert "open(" not in (ATTACK / "exfil.py").read_text(encoding="utf-8")
