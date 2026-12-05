"""Attacker-side upload sink for the exfiltration demo (card C4.3, contract §6.3).

Accepts ``POST /upload``, reads and DISCARDS the body (nothing is ever written to disk), and
prints the receive rate once per second. Only clients on private addresses are served.

    py tools\\attack\\sink_server.py --port 9000 [--host 0.0.0.0]
"""

from __future__ import annotations

import argparse
import itertools
import json
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _safety  # noqa: E402

CHUNK = 64 * 1024
MB = 1_000_000
TICK_S = 1.0


def _is_private(addr: str) -> bool:
    return _safety.is_private_addr(addr)


class _Handler(BaseHTTPRequestHandler):
    server_version = "BVLSink/1.0"
    sink: "SinkServer"  # set on the per-server subclass

    def log_message(self, format, *args):  # keep the console to the [sink] lines only
        pass

    def _reply(self, code: int, body: bytes, ctype: str = "text/plain") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _guard(self) -> bool:
        if _is_private(self.client_address[0]):
            return True
        self.close_connection = True
        self._reply(403, b"forbidden: private clients only")
        return False

    def do_GET(self):
        if not self._guard():
            return
        if self.path == "/health":
            self._reply(200, b"ok")
        else:
            self._reply(404, b"not found")

    def do_POST(self):
        if not self._guard():
            return
        if self.path != "/upload":
            self.close_connection = True
            self._reply(404, b"not found")
            return
        raw = self.headers.get("Content-Length")
        if raw is None or "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            self.close_connection = True
            self._reply(411, b"Content-Length required")
            return
        try:
            length = int(raw)
            if length < 0:
                raise ValueError
        except ValueError:
            self.close_connection = True
            self._reply(400, b"bad Content-Length")
            return
        received = self.sink._receive(self.rfile, length, self.client_address[0])
        if received is None:  # connection broke mid-upload
            self.close_connection = True
            return
        self._reply(200, json.dumps({"received": received}).encode(), "application/json")


class SinkServer:
    def __init__(self, host: str = "0.0.0.0", port: int = 9000) -> None:
        self.host = host
        self.port = port
        self.total_bytes = 0
        self.uploads: list[dict] = []
        self._lock = threading.Lock()
        self._active: dict[int, dict] = {}
        self._ids = itertools.count(1)
        self._msgs: queue.Queue[str] = queue.Queue()
        self._stop = threading.Event()
        self._httpd: ThreadingHTTPServer | None = None
        self._threads: list[threading.Thread] = []

    # ----------------------------------------------------------- receiving
    def _receive(self, rfile, length: int, client: str) -> int | None:
        uid = next(self._ids)
        up = {"client": client, "bytes": 0, "start": None, "mark_bytes": 0, "mark_ts": None}
        with self._lock:
            self._active[uid] = up
        remaining = length
        try:
            while remaining > 0:
                chunk = rfile.read(min(CHUNK, remaining))
                if not chunk:
                    break
                n = len(chunk)  # the bytes are dropped right here
                remaining -= n
                with self._lock:
                    now = time.monotonic()
                    if up["start"] is None:
                        up["start"] = up["mark_ts"] = now
                    up["bytes"] += n
                    self.total_bytes += n
        except OSError:
            pass
        with self._lock:
            self._active.pop(uid, None)
            got = up["bytes"]
            secs = time.monotonic() - up["start"] if up["start"] is not None else 0.0
            ok = remaining == 0
            self.uploads.append({"client": client, "bytes": got, "seconds": secs, "ok": ok})
        if ok:
            avg = got / MB / secs if secs > 0 else 0.0
            self._msgs.put(f"[sink] upload finished: {got / MB:.1f} MB in {secs:.1f} s (avg {avg:.1f} MB/s)")
            return got
        self._msgs.put(f"[sink] upload aborted after {got / MB:.1f} MB")
        return None

    # -------------------------------------------------------------- ticker
    def _drain(self) -> None:
        while True:
            try:
                line = self._msgs.get_nowait()
            except queue.Empty:
                return
            print(line, flush=True)

    def _ticker(self) -> None:
        """The only thread that prints after startup (no interleaved lines)."""
        while not self._stop.wait(0.1):
            now = time.monotonic()
            lines = []
            with self._lock:
                for up in self._active.values():
                    if up["start"] is None or now - up["mark_ts"] < TICK_S:
                        continue
                    rate = (up["bytes"] - up["mark_bytes"]) / MB / (now - up["mark_ts"])
                    up["mark_bytes"], up["mark_ts"] = up["bytes"], now
                    lines.append(f"[sink] {up['bytes'] / MB:.1f} MB received, {rate:.1f} MB/s (from {up['client']})")
            for line in lines:
                print(line, flush=True)
            self._drain()
        self._drain()

    # ------------------------------------------------------------- control
    def start(self) -> None:
        handler = type("SinkHandler", (_Handler,), {"sink": self})
        self._httpd = ThreadingHTTPServer((self.host, self.port), handler)
        self._httpd.daemon_threads = True
        self.port = self._httpd.server_address[1]
        self._stop.clear()
        print(f"[sink] listening on {self.host}:{self.port} (discarding all uploads)", flush=True)
        self._threads = [
            threading.Thread(target=self._httpd.serve_forever, name="sink-http", daemon=True),
            threading.Thread(target=self._ticker, name="sink-ticker", daemon=True),
        ]
        for t in self._threads:
            t.start()

    def stop(self) -> None:
        if self._httpd is None:
            return
        self._httpd.shutdown()
        self._httpd.server_close()
        self._stop.set()
        for t in self._threads:
            t.join(5)
        self._httpd = None
        self._threads = []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Upload sink for the exfiltration demo (discards everything)")
    parser.add_argument("--port", type=int, default=9000)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args(argv)
    server = SinkServer(host=args.host, port=args.port)
    server.start()
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
