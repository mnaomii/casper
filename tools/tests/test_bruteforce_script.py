import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest

ATTACK = Path(__file__).resolve().parents[1] / "attack"
sys.path.insert(0, str(ATTACK))

import bruteforce  # noqa: E402

DEMO_PASSWORDS = ("CorpAI-Demo-Ana-1", "CorpAI-Demo-Bogdan-1")


class Stub:
    """Portal stand-in: 401/bad_password until `lock_at`, then 429/locked_out (None = never)."""

    def __init__(self, lock_at=5):
        self.lock_at = lock_at
        self.requests = []
        stub = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                stub.requests.append((self.path, parse_qs(self.rfile.read(n).decode())))
                locked = stub.lock_at is not None and len(stub.requests) >= stub.lock_at
                self.send_response(429 if locked else 401)
                self.send_header("X-CorpAI-Decision", "locked_out" if locked else "bad_password")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def url(self):
        return f"http://127.0.0.1:{self.port}"


@pytest.fixture
def stub_factory():
    made = []

    def make(lock_at=5):
        s = Stub(lock_at)
        made.append(s)
        return s

    yield make
    for s in made:
        s.server.shutdown()
        s.server.server_close()


def test_wordlist_is_synthetic():
    lines = (ATTACK / "small.txt").read_text(encoding="utf-8").splitlines()
    assert lines == [f"guess-{i:02d}" for i in range(1, 21)]
    text = "\n".join(lines)
    for pw in DEMO_PASSWORDS:
        assert pw not in text


def test_stops_at_lockout(stub_factory, capsys):
    stub = stub_factory(lock_at=5)
    code = bruteforce.main(["--portal", stub.url(), "--user", "ana", "--delay", "0"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert len(stub.requests) == 5
    assert '[bruteforce] try 4/20 "guess-04" -> DECISION: WRONG PASSWORD' in out
    assert '[bruteforce] try 5/20 "guess-05" -> DECISION: RATE-LIMITED' in out
    assert out.rstrip().endswith("[bruteforce] stopped: locked out after 5 tries")
    assert f"[attack-sim] about to: try 20 passwords against {stub.url()}/login as user 'ana'" in out
    path, form = stub.requests[0]
    assert path == "/login" and form == {"username": ["ana"], "password": ["guess-01"]}
    for _, form in stub.requests:
        assert form["password"][0] not in DEMO_PASSWORDS


def test_no_lockout_exit_1(stub_factory, capsys):
    stub = stub_factory(lock_at=None)
    assert bruteforce.main(["--portal", stub.url(), "--user", "ana", "--delay", "0"]) == 1
    assert len(stub.requests) == 20
    assert "[bruteforce] finished 20 tries, no lockout triggered" in capsys.readouterr().out


def test_public_portal_refused(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(bruteforce.httpx, "Client", lambda *a, **k: calls.append(a))
    assert bruteforce.main(["--portal", "http://8.8.8.8:8100", "--user", "ana"]) == 2
    assert calls == []
    assert "REFUSED" in capsys.readouterr().err


def test_connection_error_exit_1(capsys):
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    assert bruteforce.main(["--portal", f"http://127.0.0.1:{port}", "--user", "ana", "--delay", "0"]) == 1
    assert "[bruteforce] connection error: " in capsys.readouterr().out


def test_custom_wordlist_skips_blank_lines(stub_factory, tmp_path, capsys):
    wl = tmp_path / "w.txt"
    wl.write_text("a1\n\n  \nb2\n", encoding="utf-8")
    stub = stub_factory(lock_at=None)
    assert bruteforce.main(["--portal", stub.url(), "--user", "ana", "--wordlist", str(wl), "--delay", "0"]) == 1
    assert [f["password"][0] for _, f in stub.requests] == ["a1", "b2"]
    assert '[bruteforce] try 2/2 "b2"' in capsys.readouterr().out
