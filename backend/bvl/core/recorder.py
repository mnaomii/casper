"""Append-only JSONL event log: data/events-YYYYMMDD.jsonl (local date of ev["ts"])."""
import hashlib
import json
import logging
import time
from pathlib import Path

log = logging.getLogger("bvl")
GENESIS = "0" * 64


def _canon(ev: dict) -> str:
    return json.dumps(ev, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _link(prev: str, ev: dict) -> str:
    return hashlib.sha256((prev + _canon(ev)).encode("utf-8")).hexdigest()


def verify_file(path: Path) -> dict:
    """Recompute the chain from GENESIS; first_bad_line is 1-based."""
    prev, n = GENESIS, 0
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            try:
                ev = json.loads(line)
                h, p = ev.pop("hash"), ev.pop("prev_hash")
                good = p == prev and h == _link(prev, ev)
            except (ValueError, KeyError, AttributeError):
                good = False
            if not good:
                return {"ok": False, "checked": n, "first_bad_line": n}
            prev = h
    return {"ok": True, "checked": n, "first_bad_line": None}


class Recorder:
    def __init__(self, data_dir: Path, clock=time.time, chain: bool = False):
        self.data_dir = Path(data_dir)
        self.clock = clock
        self.chain = chain  # used by B1.8b
        self._last: dict[Path, str] = {}  # chain head per file
        self._buf: list[tuple[Path, str]] = []
        self._closed = False
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            log.exception("recorder: cannot create %s", self.data_dir)

    def path_for(self, ts: float) -> Path:
        return self.data_dir / f"events-{time.strftime('%Y%m%d', time.localtime(ts))}.jsonl"

    def write(self, ev: dict) -> None:
        if self._closed:
            return
        try:
            ts = ev.get("ts")
            path = self.path_for(ts if isinstance(ts, (int, float)) else self.clock())
            if self.chain:
                prev = self._head(path)
                h = _link(prev, ev)
                line = json.dumps({**ev, "prev_hash": prev, "hash": h}, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False)
                self._last[path] = h
            else:
                line = json.dumps(ev, ensure_ascii=False)
            self._buf.append((path, line))
        except Exception:
            log.exception("recorder: cannot serialise event")

    def _head(self, path: Path) -> str:
        if path not in self._last:
            h = GENESIS  # continue from the file's last line after a restart
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
                if lines:
                    h = json.loads(lines[-1]).get("hash", GENESIS)
            except (OSError, ValueError, AttributeError):
                pass
            self._last[path] = h
        return self._last[path]

    def flush(self) -> None:
        buf, self._buf = self._buf, []
        by_path: dict[Path, list[str]] = {}
        for p, line in buf:
            by_path.setdefault(p, []).append(line)
        for p, lines in by_path.items():
            try:
                self.data_dir.mkdir(parents=True, exist_ok=True)
                with open(p, "a", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                log.exception("recorder: cannot write %s", p)

    def close(self) -> None:
        self.flush()
        self._closed = True
