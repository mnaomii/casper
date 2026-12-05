"""Per-IP login lockout for the portal (card C2.6, contract §15 ``bruteforce``).

5 wrong passwords inside 60 s lock the IP out for 300 s. In memory only (demo grade).
"""

from __future__ import annotations

import math
import threading
import time

# Same numbers as config/rules.yaml `bruteforce` (used by the backend's BruteforceRule).
MAX_FAILURES = 5
WINDOW_S = 60.0
BLOCK_S = 300.0


class LoginLimiter:
    def __init__(self, max_failures: int = MAX_FAILURES, window_s: float = WINDOW_S, block_s: float = BLOCK_S,
                 clock=time.time) -> None:
        self.max_failures = max_failures
        self.window_s = window_s
        self.block_s = block_s
        self._clock = clock
        self._failures: dict[str, list[float]] = {}
        self._blocked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def _blocked_left(self, ip: str, now: float) -> float:
        until = self._blocked_until.get(ip)
        if until is None:
            return 0.0
        if now >= until:
            del self._blocked_until[ip]
            return 0.0
        return until - now

    def is_blocked(self, ip: str) -> bool:
        with self._lock:
            return self._blocked_left(ip, self._clock()) > 0

    def record_failure(self, ip: str) -> bool:
        """Count one wrong password; True if the IP is blocked after it."""
        with self._lock:
            now = self._clock()
            if self._blocked_left(ip, now) > 0:
                return True
            recent = [t for t in self._failures.get(ip, []) if now - t < self.window_s]
            recent.append(now)
            if len(recent) >= self.max_failures:
                self._blocked_until[ip] = now + self.block_s
                self._failures.pop(ip, None)
                return True
            self._failures[ip] = recent
            return False

    def reset(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)
            self._blocked_until.pop(ip, None)

    def retry_after(self, ip: str) -> int:
        with self._lock:
            return math.ceil(self._blocked_left(ip, self._clock()))
