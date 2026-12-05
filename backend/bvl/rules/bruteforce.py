"""Brute-force rule (role C, card C3.3; contract §11.2 ``auth.attempt``, §13, §15, §24.2).

Many wrong passwords from one source IP inside ``window_s`` -> ``alert.bruteforce`` and the IP is
denied by ``on_auth_check`` for ``block_s``. Uses event timestamps only (never wall clock).
"""

from __future__ import annotations

from bvl.rules.c_common import Decision, Rule

CSF = ["PR.AA-03", "DE.CM-01", "DE.AE-02"]
DEFAULTS = {"max_failures": 5, "window_s": 60, "block_s": 300}


def _block_text(block_s: float) -> str:
    return f"{block_s / 60:g} min" if block_s % 60 == 0 else f"{block_s:g} s"


class BruteforceRule(Rule):
    name = "bruteforce"
    subscribes = ("auth.attempt",)

    def __init__(self) -> None:
        self._fails: dict[str, list[float]] = {}      # ip -> failure timestamps in the window
        self._fail_ids: dict[str, list[str]] = {}     # ip -> event ids, parallel to _fails
        self._blocked: dict[str, float] = {}          # ip -> blocked until (event time)

    def _cfg(self, ctx) -> dict:
        cfg = dict(DEFAULTS)
        cfg.update(ctx.config(self.name) or {})
        return cfg

    def on_event(self, ev, st, ctx) -> None:
        d = ev.get("data") or {}
        if d.get("password_ok") is not False:
            return
        ip = d.get("source_ip")
        if not ip or ip == "local":
            return
        cfg = self._cfg(ctx)
        max_failures, window_s, block_s = int(cfg["max_failures"]), float(cfg["window_s"]), float(cfg["block_s"])
        ts = float(ev["ts"])
        user = str(d.get("user") or "?")

        self._prune(ts - window_s)
        times = self._fails.setdefault(ip, [])
        ids = self._fail_ids.setdefault(ip, [])
        times.append(ts)
        ids.append(ev.get("id"))
        n = len(times)
        if n < max_failures:
            return
        self._blocked[ip] = ts + block_s
        if not ctx.cooldown(f"bruteforce:{ip}", block_s):
            return
        block = _block_text(block_s)
        ctx.alert(
            "alert.bruteforce", severity="high",
            title=f"Brute force from {ip} against {user}"[:80],
            explanation=(f"{n} wrong passwords for {user} from {ip} within {window_s:g} s. "
                         f"Looks like an automated guessing attack: source blocked for {block}."),
            response=f"source IP blocked for {block}", csf=list(CSF), host=None,
            data={"source_ip": ip, "user": user, "failures": n, "window_s": window_s, "block_s": block_s},
            related=[i for i in ids if i])

    def _prune(self, cutoff: float) -> None:
        """Forget failures older than the window, for every IP (keeps memory bounded)."""
        for ip in list(self._fails):
            times, ids = self._fails[ip], self._fail_ids[ip]
            keep = [i for i, t in enumerate(times) if t >= cutoff]
            if not keep:
                del self._fails[ip], self._fail_ids[ip]
            elif len(keep) != len(times):
                self._fails[ip] = [times[i] for i in keep]
                self._fail_ids[ip] = [ids[i] for i in keep]

    def on_auth_check(self, req, st, ctx):
        ip = req.get("source_ip")
        until = self._blocked.get(ip)
        if until is None:
            return None
        if until > ctx.now():
            return Decision("deny", f"Too many failed logins from {ip}")
        del self._blocked[ip]
        return None
