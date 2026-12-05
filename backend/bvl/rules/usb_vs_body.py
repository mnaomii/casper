"""USB vs body rule (D3.2): a USB drive plugged in with nobody badged at the desk."""
from pathlib import Path

import yaml

from bvl.core.engine import Rule

REPO_ROOT = Path(__file__).resolve().parents[3]
HOSTS_PATH = REPO_ROOT / "config" / "hosts.yaml"
CSF_TAGS = {"alert.usb_intrusion": ["DE.CM-02", "DE.CM-09", "DE.AE-03"]}
COOLDOWN_S = 30


def zone_for_host(host: str) -> str | None:
    try:
        with open(HOSTS_PATH, encoding="utf-8") as f:
            doc = yaml.safe_load(f) or {}
        return ((doc.get("hosts") or {}).get(host) or {}).get("zone")
    except Exception:
        return None


class UsbVsBodyRule(Rule):
    name = "usb_vs_body"
    subscribes = ("usb.inserted",)

    def on_event(self, ev, st, ctx) -> None:
        if ev.get("type") != "usb.inserted":
            return
        host = ev["host"]
        data = ev.get("data") or {}
        cfg = ctx.config("usb_vs_body")
        zone = ((data.get("body_check") or {}).get("zone") or ev.get("zone")
                or zone_for_host(host) or "desk")
        ledger = st.extras.get("badge_ledger")
        unbadged = ledger.has_unbadged_inside() if ledger else False
        body = st.body_in(zone)
        if unbadged or not body:
            if not ctx.cooldown(f"usb_intrusion:{host}", COOLDOWN_S):
                return
            locked = cfg.get("lock_on_intrusion", True)
            if locked:
                ctx.command(host, "lock", reason="usb_intrusion")
            prior = ctx.recent("alert.ghost", 120) + ctx.recent("alert.tailgate", 120)
            prior.sort(key=lambda e: (e["ts"], e["id"]))
            ctx.alert(
                "alert.usb_intrusion", severity="high", zone=zone, host=host,
                title=f"USB drive plugged into {host} with nobody badged at the desk",
                explanation=(f"A USB drive was plugged into {host} while nobody with a badge "
                             "was at the desk." + (" Laptop locked." if locked else "")),
                response=(f"Locked {host}" if locked else "alert only"),
                csf=CSF_TAGS["alert.usb_intrusion"],
                data={"drive": data.get("drive"),
                      "volume_serial_hash": data.get("volume_serial_hash"),
                      "unbadged_inside": unbadged, "body_in_zone": body},
                related=[ev["id"]] + [e["id"] for e in prior],
            )
        else:
            swipes = ctx.recent("badge.swipe", 86400, data__authorized=True)
            holder = swipes[-1]["data"].get("holder") if swipes else "unknown"
            ctx.emit("usb.allowed", severity="info", layer="digital", zone=zone, host=host,
                     title="USB drive inserted by badged user at desk",
                     data={"host": host, "drive": data.get("drive"), "holder": holder},
                     related=[ev["id"]])

    def on_tick(self, now, st, ctx) -> None:
        pass
