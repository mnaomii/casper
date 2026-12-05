"""Exfiltration rule (role C, card C3.2; contract §11.2 ``net.upload_spike``, §13, §24.2, R5).

A non-allowlisted upload spike is classified by who is physically at the desk:

* nobody                          -> remote_malware     (critical)
* someone without a valid badge   -> physical_intruder  (critical)
* a badged person                 -> insider            (high)

All three suspend the process first (so the stalled upload releases nothing more) and then
isolate the host. One alert + containment per host per ``cooldown_s``.
"""

from __future__ import annotations

from bvl.rules.c_common import Bindings, Rule, pretty_bytes

CSF = ["PR.DS-02", "DE.CM-01", "DE.CM-09", "DE.AE-03", "DE.AE-08"]
DEFAULTS = {"cooldown_s": 60}

_SEVERITY = {"remote_malware": "critical", "physical_intruder": "critical", "insider": "high"}
_TAIL = {
    "remote_malware": ("while nobody was at the desk. Classified as remote attacker or malware: "
                       "process suspended, {host} isolated."),
    "insider": ("while a badged person was at the desk. Classified as insider or user action: "
                "process suspended, {host} isolated."),
    "physical_intruder": ("while someone without a valid badge was at the desk. Classified as physical intruder: "
                          "process suspended, {host} isolated. Security: go to the room now."),
}


class ExfilRule(Rule):
    name = "exfil"
    subscribes = ("net.upload_spike",)

    def __init__(self, bindings: Bindings | None = None) -> None:
        self.bindings = bindings or Bindings()

    def _cfg(self, ctx) -> dict:
        cfg = dict(DEFAULTS)
        cfg.update(ctx.config(self.name) or {})
        return cfg

    def on_event(self, ev, st, ctx) -> None:
        d = ev.get("data") or {}
        if d.get("allowlisted"):
            return
        host = ev.get("host")
        zone = self.bindings.zone_for_host(host) if host else None
        body = bool(zone) and st.body_in(zone)
        ledger = (getattr(st, "extras", None) or {}).get("badge_ledger")
        unbadged = bool(ledger and ledger.has_unbadged_inside())
        if not body:
            cls = "remote_malware"
        elif unbadged:
            cls = "physical_intruder"
        else:
            cls = "insider"

        if not ctx.cooldown(f"exfil:{host}", self._cfg(ctx)["cooldown_s"]):
            return

        pid = d.get("pid")
        process = d.get("process") or "unknown process"
        bytes_total = d.get("bytes_total") or 0
        dest = f"{d.get('remote_ip')}:{d.get('remote_port')}"
        explanation = (f"A program ({process}, pid {pid}) on {host} uploaded {pretty_bytes(bytes_total)} to {dest}, "
                       f"which is not on the allowlist, " + _TAIL[cls].format(host=host))
        ctx.alert(
            "alert.exfiltration", severity=_SEVERITY[cls],
            title=f"Exfiltration from {host}: {process}"[:80],
            explanation=explanation, response="process suspended, host isolated", csf=list(CSF),
            zone=zone, host=host,
            data={"classification": cls, "pid": pid, "process": process, "remote_ip": d.get("remote_ip"),
                  "remote_port": d.get("remote_port"), "bytes_total": bytes_total, "rate_bps": d.get("rate_bps")},
            related=[ev["id"]])
        # Alert first so the timeline reads alert -> suspend -> isolate (C3.5); the gap is microseconds.
        if isinstance(pid, int) and not isinstance(pid, bool):  # suspend first, then isolate
            ctx.command(host, "suspend", {"pid": pid}, reason="exfiltration")
        ctx.command(host, "isolate", None, reason="exfiltration")
