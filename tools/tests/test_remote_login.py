import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "attack"))

import remote_login  # noqa: E402

PW = "S3cret-Stolen-Pw"
BLOCKED = ("Access blocked: physical presence at your workstation could not be verified. "
           "Security has been notified.")
MODES = {
    "allow": (303, "allow"),
    "deny": (403, "deny"),
    "bad": (401, "bad_password"),
    "locked": (429, "locked_out"),
    "error": (500, None),
    "nohdr403": (403, None),
}


class Stub:
    def __init__(self):
        self.mode = "deny"
        self.requests = []
        stub = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                stub.requests.append((self.path, self.rfile.read(n).decode()))
                code, hdr = MODES[stub.mode]
                self.send_response(code)
                if hdr:
                    self.send_header("X-CorpAI-Decision", hdr)
                if code == 303:
                    self.send_header("Location", "/chat")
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
def stub():
    s = Stub()
    yield s
    s.server.shutdown()
    s.server.server_close()


def run(stub_url, capsys):
    code = remote_login.main(["--portal", stub_url, "--user", "ana", "--password", PW])
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.mark.parametrize("mode,exit_code,line", [
    ("allow", 0, "DECISION: ALLOWED (session cookie issued)"),
    ("deny", 3, f"DECISION: DENIED - {BLOCKED}"),
    ("bad", 4, "DECISION: WRONG PASSWORD"),
    ("locked", 5, "DECISION: RATE-LIMITED (this IP is locked out)"),
    ("error", 1, "DECISION: UNKNOWN (HTTP 500)"),
    ("nohdr403", 3, f"DECISION: DENIED - {BLOCKED}"),
])
def test_decisions(stub, capsys, mode, exit_code, line):
    stub.mode = mode
    code, out, err = run(stub.url(), capsys)
    assert code == exit_code
    lines = out.splitlines()
    assert lines[0] == (f"[attack-sim] about to: POST {stub.url()}/login as user 'ana' -> 127.0.0.1 "
                        "(private LAN only)")
    assert lines[1] == f"Portal replied HTTP {MODES[mode][0]}"
    assert lines[2] == line
    assert PW not in out and PW not in err
    path, body = stub.requests[-1]
    assert path == "/login" and "username=ana" in body


def test_public_target_refused(capsys):
    with pytest.raises(SystemExit) as exc:
        remote_login.main(["--portal", "http://8.8.8.8:8100", "--user", "ana", "--password", PW])
    assert exc.value.code == 2
    assert PW not in capsys.readouterr().out


def test_unreachable(capsys):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    code, out, err = run(f"http://127.0.0.1:{port}", capsys)
    assert code == 1
    assert f"ERROR: cannot reach http://127.0.0.1:{port}" in out
    assert PW not in out and PW not in err


def test_decision_text_mapping():
    assert remote_login.decision_text(200, "allow")[1] == 0
    assert remote_login.decision_text(418, None) == ("DECISION: UNKNOWN (HTTP 418)", 1)
