"""Suspend / resume a process without killing it (card C1.4, contract §12.2).

Suspending keeps the process (and its memory) around for inspection. Critical Windows
processes, very low pids and the agent itself are always refused.
"""

from __future__ import annotations

import os

import psutil

PROTECTED_NAMES = {"csrss.exe", "wininit.exe", "lsass.exe", "services.exe", "winlogon.exe"}  # compared lower-case
SUSPENDED: set[int] = set()  # pids this agent suspended (C1.6 resumes them on release)


def _refused(what) -> tuple[bool, str]:
    return False, f"refused: critical process {what}"


def suspend_pid(pid: int, own_pid: int | None = None) -> tuple[bool, str]:
    if pid < 10 or pid == (own_pid or os.getpid()):
        return _refused(pid)
    try:
        p = psutil.Process(pid)
        name = p.name()
        if name.lower() in PROTECTED_NAMES:
            return _refused(name)
        p.suspend()
    except psutil.NoSuchProcess:
        return False, f"no such process {pid}"
    except psutil.AccessDenied:
        return False, f"access denied {pid}"
    SUSPENDED.add(pid)
    return True, f"suspended pid {pid} ({name})"


def resume_pid(pid: int) -> tuple[bool, str]:
    try:
        p = psutil.Process(pid)
        name = p.name()
        p.resume()
    except psutil.NoSuchProcess:
        SUSPENDED.discard(pid)
        return False, f"no such process {pid}"
    except psutil.AccessDenied:
        return False, f"access denied {pid}"
    SUSPENDED.discard(pid)
    return True, f"resumed pid {pid} ({name})"
