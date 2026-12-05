"""Response actions executed by the desk agent (card C1.2).

Windows APIs are touched only inside functions, so this module imports on Linux.
"""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys

log = logging.getLogger("actions")


def lock_workstation() -> tuple[bool, str]:
    """Lock the interactive Windows session (scenarios 3 and 4)."""
    if sys.platform != "win32":
        return False, "lock not supported on this OS"
    ok = bool(ctypes.windll.user32.LockWorkStation())
    if ok:
        return True, "workstation locked"
    err = ctypes.GetLastError()
    # Fallback from the card's "If blocked": rundll32 in the same session.
    try:
        r = subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], timeout=3, capture_output=True)
        if r.returncode == 0:
            log.warning("LockWorkStation failed (error %s); rundll32 fallback used", err)
            return True, "workstation locked (rundll32 fallback)"
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("rundll32 fallback failed: %s", exc)
    return False, f"LockWorkStation failed (error {err})"
