"""Session monitor: Windows lock screen -> auth.lock / auth.unlock events (card C1.3).

No admin rights or event-log auditing needed: the lock screen is showing while
``LogonUI.exe`` runs. A 1 s debounce hides short flickers.
"""

from __future__ import annotations

import logging
import sys
import time

import psutil

log = logging.getLogger("session_monitor")


def logonui_running() -> bool:
    if sys.platform != "win32":
        return False
    for p in psutil.process_iter(["name"]):
        try:
            name = p.info.get("name")
        except psutil.Error:
            continue
        if name and name.lower() == "logonui.exe":
            return True
    return False


class SessionMonitor:
    def __init__(self, host: str, user: str, emit, last_lock_cmd_ts, *, probe=logonui_running,
                 clock=time.time, debounce_s: float = 1.0, by_window_s: float = 3.0) -> None:
        self.host = host
        self.user = user
        self._emit = emit
        self._last_lock_cmd_ts = last_lock_cmd_ts
        self._probe = probe
        self._clock = clock
        self.debounce_s = debounce_s
        self.by_window_s = by_window_s
        self.locked: bool | None = None
        self._cand: tuple[bool, float] | None = None

    def tick(self) -> None:
        raw = bool(self._probe())
        now = self._clock()
        if self.locked is None:
            self.locked = raw
            log.info("initial session state: %s", "locked" if raw else "unlocked")
            return
        if raw == self.locked:
            self._cand = None
            return
        if self._cand is None or self._cand[0] != raw:
            self._cand = (raw, now)
            return
        if now - self._cand[1] < self.debounce_s:
            return
        self.locked = raw
        self._cand = None
        if raw:
            ts = self._last_lock_cmd_ts()
            by = "bvl" if ts is not None and 0 <= now - ts <= self.by_window_s + self.debounce_s else "user"
            self._emit({"type": "auth.lock", "severity": "info", "title": f"{self.host} locked (by {by})",
                        "data": {"user": self.user, "by": by}})
        else:
            self._emit({"type": "auth.unlock", "severity": "info", "title": f"{self.host} unlocked by {self.user}",
                        "data": {"user": self.user}})
