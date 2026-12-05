"""One backend per data directory: an exclusive OS lock on ``data/backend.lock``.

Two backends on the same ``data/`` both append to ``events-YYYYMMDD.jsonl``. Each keeps its own chain head
in memory, so the hash chain forks and ``/api/audit/verify`` reports the log as tampered. On Windows a
second uvicorn can even start on the same port when one binds 127.0.0.1 and the other 0.0.0.0.

The lock is held for the life of the process and released by the OS when it exits or is killed, so a
crash never leaves a stale lock behind.
"""

from __future__ import annotations

import os
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl


_LOCK_AT = 1 << 30   # Windows: lock one byte far past the pid text, so the file stays readable while locked


class AlreadyRunning(RuntimeError):
    """Another backend holds the lock on this data directory."""


class InstanceLock:
    def __init__(self, data_dir: str | Path, name: str = "backend.lock"):
        self.path = Path(data_dir) / name
        self._fh = None

    def acquire(self) -> "InstanceLock":
        if self._fh is not None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+")
        try:
            if os.name == "nt":
                fh.seek(_LOCK_AT)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            raise AlreadyRunning(
                f"another backend is already running on {self.path.parent} ({self.path.name} is locked): "
                "stop it first, two backends fork the audit log") from None
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        self._fh = fh
        return self

    def release(self) -> None:
        fh, self._fh = self._fh, None
        if fh is None:
            return
        try:
            if os.name == "nt":
                fh.seek(_LOCK_AT)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()
