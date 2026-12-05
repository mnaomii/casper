"""Create and validate events (contract §11). Every producer goes through here."""
import logging
import secrets
import time

try:
    from bvl import csf
except ImportError:  # D's module may not exist yet; B6.6 checks ids in CI later
    csf = None
    logging.getLogger("bvl").warning("bvl.csf missing: CSF ids in events are not checked")

SEVERITIES = ("info", "low", "medium", "high", "critical")
LAYERS = ("physical", "digital", "radio", "response", "system")

_PREFIX_LAYER = {
    "zone": "physical", "door": "physical", "badge": "physical", "sensing": "physical", "mmw": "physical",
    "auth": "digital", "net": "digital", "usb": "digital",
    "radio": "radio", "response": "response", "system": "system",
}


def infer_layer(type: str, related_layer: str | None = None) -> str:
    prefix = type.split(".", 1)[0]
    if prefix == "alert":
        return related_layer or "system"
    return _PREFIX_LAYER.get(prefix, "system")


def make_event(type: str, *, severity: str = "info", layer: str | None = None, source: str,
               title: str, zone: str | None = None, host: str | None = None, data: dict | None = None,
               related=(), source_ts: float | None = None, related_layer: str | None = None,
               clock=time.time) -> dict:
    if len(title) > 80:
        title = title[:79] + "…"
    return {
        "id": "e_" + secrets.token_hex(6),
        "ts": clock(),
        "source_ts": source_ts,
        "type": type,
        "layer": layer or infer_layer(type, related_layer),
        "severity": severity,
        "source": source,
        "title": title,
        "zone": zone,
        "host": host,
        "data": {} if data is None else data,
        "related": list(related),
    }


def validate_event(ev: dict) -> None:
    for key in ("type", "layer", "severity", "source", "title"):
        if key not in ev:
            raise ValueError(f"missing field: {key}")
    t = ev["type"]
    if "." not in t:
        raise ValueError(f"type must be dotted, got {t!r}")
    if ev["severity"] not in SEVERITIES:
        raise ValueError(f"unknown severity {ev['severity']!r}")
    if ev["layer"] not in LAYERS:
        raise ValueError(f"unknown layer {ev['layer']!r}")
    if not ev["title"]:
        raise ValueError("title is empty")
    data = ev.get("data") or {}
    if t.startswith("alert."):
        if ev["severity"] not in ("medium", "high", "critical"):
            raise ValueError(f"{t}: alert severity must be medium/high/critical, got {ev['severity']!r}")
        for key in ("explanation", "response"):
            if not data.get(key):
                raise ValueError(f"{t}: data.{key} is missing or empty")
        if not isinstance(data.get("csf"), list) or not data["csf"]:
            raise ValueError(f"{t}: data.csf must be a non-empty list")
    if "csf" in data and csf is not None:
        csf.check(data["csf"])  # raises ValueError on an unknown id


def complete_incoming(raw: dict, clock=time.time) -> dict:
    """Finish an event sent by a producer: backend owns id, ts and body_check."""
    for key in ("type", "source", "title"):
        if not isinstance(raw.get(key), str):
            raise ValueError(f"missing or non-string field: {key}")
    data = raw.get("data") or {}
    related = raw.get("related") or []
    if not isinstance(data, dict) or not isinstance(related, list):
        raise ValueError("data must be an object and related a list")
    data = {k: v for k, v in data.items() if k != "body_check"}  # producers never set it (§11.1)
    ev = make_event(raw["type"], severity=raw.get("severity", "info"), layer=raw.get("layer"),
                    source=raw["source"], title=raw["title"], zone=raw.get("zone"), host=raw.get("host"),
                    data=data, related=related, source_ts=raw.get("source_ts"), clock=clock)
    validate_event(ev)
    return ev
