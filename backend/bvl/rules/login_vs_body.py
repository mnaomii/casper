"""Login-vs-Body rule (role C, card C3.1; contract §11.2, §13, §24.2).

* Portal login (``on_auth_check``): deny when nobody is physically at the user's desk and lock
  the desk; say "Login verified by physical presence" (``auth.verified``) when a body is there.
* ``auth.unlock`` on a desk that stays empty for ``unlock_grace_s``: alert and lock again.
* A successful Windows logon read from the Security log (``auth.attempt`` kind ``windows``, card
  C1.10, RDP included) on a desk that stays empty: ``alert.login_no_body`` and lock (containment,
  the logon already happened).

Policy choice: when room sensing is unavailable (uncalibrated / blinded) logins are allowed with
a medium warning (availability over security; documented gap for the pitch).
"""

from __future__ import annotations

from bvl.rules.c_common import Bindings, Decision, Rule, presence_available, sensing_state

CSF = ["PR.AA-03", "DE.CM-03", "DE.AE-03"]
DEFAULTS = {"lock_on_deny": True, "unlock_grace_s": 2.0, "cooldown_s": 30}


class LoginVsBodyRule(Rule):
    name = "login_vs_body"
    subscribes = ("auth.unlock", "auth.attempt")

    def __init__(self, bindings: Bindings | None = None) -> None:
        self.bindings = bindings or Bindings()
        self._pending: dict[str, dict] = {}  # host -> {id, ts, kind, user, logon_type}; first one wins

    def _cfg(self, ctx) -> dict:
        cfg = dict(DEFAULTS)
        cfg.update(ctx.config(self.name) or {})
        return cfg

    # ------------------------------------------------------------ portal login
    def on_auth_check(self, req, st, ctx):
        cfg = self._cfg(ctx)
        user = str(req.get("user") or "").lower()
        ip = req.get("source_ip")
        kind = req.get("kind")
        host, zone = self.bindings.for_user(user)
        if host is None:
            host = req.get("host_hint")
        if zone is None and host:
            zone = self.bindings.zone_for_host(host)
        if not zone:
            return None  # user not bound to a desk: no objection
        name = self.bindings.display_name(user)
        cooldown_s = cfg["cooldown_s"]

        if not presence_available(st):
            sensing = sensing_state(st)
            if ctx.cooldown(f"login_degraded:{user}", cooldown_s):
                ctx.alert(
                    "alert.login_no_body", severity="medium",
                    title=f"Login allowed: presence unavailable ({sensing})"[:80],
                    explanation=(f"{name}'s password was accepted from {ip} but the room sensing is {sensing}, "
                                 f"so presence at {host} could not be checked. Login allowed with a warning."),
                    response="alert only", csf=list(CSF), zone=zone, host=host,
                    data={"user": user, "source_ip": ip, "degraded": True, "sensing": sensing})
            return None

        if st.body_in(zone):
            ctx.emit("auth.verified", severity="info", layer="digital", title="Login verified by physical presence",
                     zone=zone, host=host, data={"user": user, "host": host, "zone": zone})
            return None

        decision = Decision("deny", f"No one is physically at {host}")
        if ctx.cooldown(f"login_no_body:{user}", cooldown_s):
            lock = bool(cfg["lock_on_deny"])
            attempts = ctx.recent("auth.attempt", 15, data__user=user, data__source_ip=ip)
            related = [attempts[-1]["id"]] if attempts else []
            tail = f"login denied, {host} locked." if lock else "login denied."
            ctx.alert(
                "alert.login_no_body", severity="high",
                title=f"Login for {user} denied: nobody at {host}"[:80],
                explanation=(f"{name}'s password was used from {ip} while nobody was at the desk. "
                             f"Treating it as stolen credentials: {tail}"),
                response=f"login denied, {host} locked" if lock else "login denied",
                csf=list(CSF), zone=zone, host=host,
                data={"user": user, "source_ip": ip, "kind": kind}, related=related)
            if lock:
                ctx.command(host, "lock", reason="login without a body")
        return decision

    # ------------------------------------------- windows unlock / windows logon
    def on_event(self, ev, st, ctx):
        etype = ev.get("type")
        d = ev.get("data") or {}
        if etype == "auth.unlock":
            entry = {"kind": "unlock"}
        elif etype == "auth.attempt" and d.get("kind") == "windows" and d.get("password_ok") is True:
            entry = {"kind": "windows_logon", "user": str(d.get("user") or "?").lower(),
                     "logon_type": d.get("logon_type")}
        else:
            return  # web attempts go through on_auth_check; failed logons are BruteforceRule's
        host = ev.get("host")
        zone = self.bindings.zone_for_host(host)
        if zone is None:
            return
        if presence_available(st) and not st.body_in(zone):
            entry.update(id=ev["id"], ts=ev["ts"])
            self._pending.setdefault(host, entry)

    def on_tick(self, now, st, ctx):
        if not self._pending:
            return
        cfg = self._cfg(ctx)
        for host, entry in list(self._pending.items()):
            zone = self.bindings.zone_for_host(host)
            if zone is None or st.body_in(zone):
                del self._pending[host]
                continue
            if now - entry["ts"] <= cfg["unlock_grace_s"]:
                continue
            del self._pending[host]
            ev_id = entry["id"]
            if entry["kind"] == "windows_logon":
                self._windows_logon_alert(host, zone, entry, cfg, ctx)
                continue
            if not ctx.cooldown(f"unlock_no_body:{host}", cfg["cooldown_s"]):
                continue
            lock = bool(cfg["lock_on_deny"])
            ctx.alert(
                "alert.unlock_no_body", severity="high",
                title=f"{host} unlocked with nobody at the desk"[:80],
                explanation=(f"{host} was unlocked while nobody was at the desk (remote desktop or automation?)."
                             + (" The session was locked again." if lock else "")),
                response=f"{host} locked" if lock else "alert only",
                csf=list(CSF), zone=zone, host=host, related=[ev_id])
            if lock:
                ctx.command(host, "lock", reason="unlock without a body")

    def _windows_logon_alert(self, host, zone, entry, cfg, ctx) -> None:
        user, logon_type = entry["user"], entry.get("logon_type")
        if not ctx.cooldown(f"login_no_body:{user}", cfg["cooldown_s"]):
            return
        lock = bool(cfg["lock_on_deny"])
        how = " remote desktop" if logon_type == 10 else ""
        ctx.alert(
            "alert.login_no_body", severity="high",
            title=f"Windows logon for {user} on {host} with nobody at the desk"[:80],
            explanation=(f"{self.bindings.display_name(user)} logged on to {host} through Windows{how} "
                         f"while nobody was at the desk."
                         + (f" Treating it as stolen credentials: {host} locked." if lock
                            else " Treating it as stolen credentials.")),
            response=f"{host} locked" if lock else "alert only",
            csf=list(CSF), zone=zone, host=host,
            data={"user": user, "kind": "windows", "logon_type": logon_type}, related=[entry["id"]])
        if lock:
            ctx.command(host, "lock", reason="windows logon without a body")
