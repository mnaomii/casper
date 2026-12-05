"""Token check and rate-limited auth-failure event (contract §17). Never log or echo the token."""
import secrets

from bvl.core.events import make_event

_WINDOW_S = 5.0


def token_ok(supplied: str | None, expected: str) -> bool:
    if not supplied or not expected:
        return False
    return secrets.compare_digest(supplied.encode(), expected.encode())


def report_auth_failure(rt, where: str, client: str) -> None:
    last = rt.__dict__.setdefault("_auth_fail_last", {})
    now = rt.clock()
    if now - last.get((where, client), -_WINDOW_S) < _WINDOW_S:
        return
    last[(where, client)] = now
    rt.bus.publish(make_event("system.auth_failure", severity="medium", source="engine",
                              title=f"Bad token on {where}", data={"where": where, "client": client},
                              clock=rt.clock))
