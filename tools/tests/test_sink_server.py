import http.client
import json
import os
import socket
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "attack"))

import sink_server  # noqa: E402

SIZE = 3_000_000


@pytest.fixture
def sink():
    s = sink_server.SinkServer(host="127.0.0.1", port=0)
    s.start()
    try:
        yield s
    finally:
        s.stop()


def _conn(sink):
    return http.client.HTTPConnection("127.0.0.1", sink.port, timeout=10)


def _wait_out(capsys, text, timeout=3.0):
    seen = ""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        seen += capsys.readouterr().out
        if text in seen:
            return seen
        time.sleep(0.05)
    return seen


def test_upload_discarded_and_counted(sink, capsys):
    c = _conn(sink)
    c.request("POST", "/upload", body=os.urandom(SIZE), headers={"Content-Length": str(SIZE)})
    r = c.getresponse()
    assert r.status == 200
    assert json.loads(r.read()) == {"received": SIZE}
    assert sink.total_bytes == SIZE
    assert sink.uploads[-1]["bytes"] == SIZE and sink.uploads[-1]["ok"] is True
    out = _wait_out(capsys, "[sink] upload finished: 3.0 MB")
    assert "[sink] upload finished: 3.0 MB" in out


def test_listening_line(capsys):
    s = sink_server.SinkServer(host="127.0.0.1", port=0)
    s.start()
    try:
        out = capsys.readouterr().out
        assert f"[sink] listening on 127.0.0.1:{s.port} (discarding all uploads)" in out
    finally:
        s.stop()


def test_health(sink):
    c = _conn(sink)
    c.request("GET", "/health")
    r = c.getresponse()
    assert r.status == 200 and r.read() == b"ok"


def _raw(sink, data: bytes) -> bytes:
    with socket.create_connection(("127.0.0.1", sink.port), timeout=5) as s:
        s.sendall(data)
        return s.recv(4096)


def test_missing_content_length_411(sink):
    resp = _raw(sink, b"POST /upload HTTP/1.1\r\nHost: x\r\n\r\n")
    assert resp.startswith(b"HTTP/1.0 411") or resp.startswith(b"HTTP/1.1 411")


def test_chunked_411(sink):
    resp = _raw(sink, b"POST /upload HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n")
    assert b" 411 " in resp.split(b"\r\n", 1)[0]


def test_unknown_path_404(sink):
    c = _conn(sink)
    c.request("GET", "/nope")
    assert c.getresponse().status == 404


def test_aborted_upload_reported(sink, capsys):
    with socket.create_connection(("127.0.0.1", sink.port), timeout=5) as s:
        s.sendall(b"POST /upload HTTP/1.1\r\nHost: x\r\nContent-Length: 1000000\r\n\r\n" + b"x" * 200_000)
        time.sleep(0.2)
    out = _wait_out(capsys, "[sink] upload aborted after 0.2 MB")
    assert "[sink] upload aborted after 0.2 MB" in out
    assert sink.uploads[-1]["ok"] is False


def test_public_client_refused(sink, monkeypatch):
    monkeypatch.setattr(sink_server, "_is_private", lambda addr: False)
    c = _conn(sink)
    c.request("POST", "/upload", body=b"abc", headers={"Content-Length": "3"})
    assert c.getresponse().status == 403
    assert sink.total_bytes == 0


def test_is_private():
    assert sink_server._is_private("127.0.0.1")
    assert sink_server._is_private("192.168.137.5")
    assert not sink_server._is_private("8.8.8.8")
    assert not sink_server._is_private("not-an-ip")


def test_progress_line_printed(sink, capsys):
    with socket.create_connection(("127.0.0.1", sink.port), timeout=5) as s:
        s.sendall(b"POST /upload HTTP/1.1\r\nHost: x\r\nContent-Length: 2000000\r\n\r\n" + b"y" * 500_000)
        out = _wait_out(capsys, "MB/s (from 127.0.0.1)", timeout=3.0)
        assert "[sink] 0.5 MB received," in out
        s.sendall(b"y" * 1_500_000)
        resp = b""
        while not resp.endswith(b"}"):
            part = s.recv(4096)
            assert part, f"connection closed early: {resp!r}"
            resp += part
        assert json.loads(resp.split(b"\r\n\r\n", 1)[1]) == {"received": 2_000_000}


def test_nothing_written_to_disk():
    src = (Path(__file__).resolve().parents[1] / "attack" / "sink_server.py").read_text(encoding="utf-8")
    for bad in ("open(", "write_bytes", "write_text", "tempfile"):
        assert bad not in src
