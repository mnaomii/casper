"""Append-only JSONL event log: data/events-YYYYMMDD.jsonl (local date of ev["ts"])."""
import json
import logging
import time
from pathlib import Path

log = logging.getLogger("bvl")


class Recorder:
    def __init__(self, data_dir: Path, clock=time.time, chain: bool = False):
        self.data_dir = Path(data_dir)
        self.clock = clock
        self.chain = chain  # used by B1.8b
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
            self._buf.append((self.path_for(ts if isinstance(ts, (int, float)) else self.clock()),
                              json.dumps(ev, ensure_ascii=False)))
        except Exception:
            log.exception("recorder: cannot serialise event")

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
