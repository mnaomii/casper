"""Where a person went (card A1.16): the recorded dot path drawn on the room map, the zones visited, CSV.

Used by the incident report (``/api/report/<alert>``: section "Where they went", ``?format=csv``) and by the
time-range export (``/api/track/export``). The path comes from ``bvl.sensing.track`` (smoothed estimate,
display/forensics only); the zone visits come from the ``zone.enter`` / ``zone.exit`` events.
"""

from __future__ import annotations

import csv
import io
import time
from html import escape
from urllib.parse import quote

MAX_EPISODE_S = 300.0       # a path in the report covers at most 5 minutes after the entry
LABEL_EVERY_S = 5.0         # a time label on the path every this many seconds
PX0, PX_SIDE = 80, 300      # same geometry as the dashboard map (dashboard/js/logic.js toPx)


def _hms(ts: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


def episode_window(alert: dict, detect: list[dict], events: list[dict], now: float) -> tuple[float, float]:
    """From the door 'in' behind the alert (else 10 s before it) until the room is empty again, at most 5 min."""
    start = next((e["ts"] for e in sorted(detect, key=lambda e: e["ts"])
                  if e.get("type") == "door.cross" and (e.get("data") or {}).get("direction") == "in"), None)
    if start is None:
        start = alert["ts"] - 10.0
    end = min(start + MAX_EPISODE_S, now)
    for e in sorted(events, key=lambda e: e["ts"]):
        d = e.get("data") or {}
        if (e["ts"] > start and e.get("type") == "door.cross" and d.get("direction") == "out"
                and d.get("occupancy_after") == 0):
            end = min(end, e["ts"])
            break
    return start, max(end, min(alert["ts"], now))


def zone_visits(events: list[dict], t0: float, t1: float, labels: dict[str, str]) -> list[dict]:
    """[{zone, label, enter, exit}] from zone.enter / zone.exit within [t0, t1]; exit None = still there at t1."""
    visits, open_ = [], {}
    for e in sorted(events, key=lambda e: e["ts"]):
        if not (t0 <= e["ts"] <= t1) or e.get("type") not in ("zone.enter", "zone.exit"):
            continue
        z = e.get("zone")
        if e["type"] == "zone.enter" and z not in open_:
            open_[z] = len(visits)
            visits.append({"zone": z, "label": labels.get(z, z), "enter": e["ts"], "exit": None})
        elif e["type"] == "zone.exit" and z in open_:
            visits[open_.pop(z)]["exit"] = e["ts"]
    return visits


def build_track(rt, t0: float, t1: float) -> dict | None:
    """Path + zone visits for [t0, t1], or None when the backend has no track feed."""
    if getattr(rt, "track", None) is None:
        return None
    zones_cfg = rt.room_cfg.get("zones") or {}
    labels = {z: str((c or {}).get("label", z)) for z, c in zones_cfg.items()}
    events = rt.bus.since(0, 10**6)
    return {"start": t0, "end": t1, "points": rt.track.points(t0, t1),
            "visits": zone_visits(events, t0, t1, labels), "room": rt.room_cfg}


def render_csv(track: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["time", "ts", "x_m", "y_m", "zone"])
    for p in track["points"]:
        w.writerow([_hms(p["ts"]), p["ts"], p["x"], p["y"], p.get("zone") or ""])
    return out.getvalue()


def _door_line(side: str, s: float) -> tuple[float, float, float, float]:
    lo, hi, a, b = PX0 + PX_SIDE / 3, PX0 + 2 * PX_SIDE / 3, PX0, PX0 + PX_SIDE
    return {"top": (lo, a, hi, a), "bottom": (lo, b, hi, b), "right": (b, lo, b, hi)}.get(side, (a, lo, a, hi))


def render_svg(track: dict) -> str:
    room = track["room"]
    side = float((room.get("room") or {}).get("side_m", 3.0)) or 3.0
    k = PX_SIDE / side

    def px(p):
        return PX0 + float(p[0]) * k, PX0 + float(p[1]) * k

    nodes = {str(n): (c or {}) for n, c in (room.get("nodes") or {}).items()}
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 460" width="460" height="460" '
             f'role="img" aria-label="Room map with the estimated path">',
             f'<rect x="{PX0}" y="{PX0}" width="{PX_SIDE}" height="{PX_SIDE}" fill="none" stroke="#5a606a" stroke-width="2"/>']
    for z, c in (room.get("zones") or {}).items():
        poly = (c or {}).get("polygon") or []
        if len(poly) >= 3:
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in map(px, poly))
            cx = sum(px(p)[0] for p in poly) / len(poly)
            cy = sum(px(p)[1] for p in poly) / len(poly)
            parts.append(f'<polygon points="{pts}" fill="#7f8a99" fill-opacity="0.10" stroke="#7f8a99" stroke-opacity="0.35"/>'
                         f'<text x="{cx:.0f}" y="{cy:.0f}" fill="#8b919a" font-size="12" text-anchor="middle">'
                         f'{escape(str((c or {}).get("label", z)))}</text>')
    for link in room.get("links") or []:
        a, _, b = str(link).partition("-")
        if a in nodes and b in nodes and nodes[a].get("pos") and nodes[b].get("pos"):
            (x1, y1), (x2, y2) = px(nodes[a]["pos"]), px(nodes[b]["pos"])
            parts.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" stroke="#5a606a" stroke-opacity="0.5"/>')
    dx1, dy1, dx2, dy2 = _door_line(str((room.get("door") or {}).get("side", "left")), side)
    parts.append(f'<line x1="{dx1:.0f}" y1="{dy1:.0f}" x2="{dx2:.0f}" y2="{dy2:.0f}" stroke="#c9ced6" stroke-width="7"/>')
    for n, c in nodes.items():
        if c.get("pos"):
            x, y = px(c["pos"])
            parts.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="9" fill="#2fbf71"/>'
                         f'<text x="{x:.0f}" y="{y + 24 if y < 230 else y - 14:.0f}" fill="#c9ced6" font-size="11" '
                         f'text-anchor="middle">{escape(str(c.get("name", n)))}</text>')
    pts = track["points"]
    if not pts:
        parts.append('<text x="230" y="40" fill="#e0a43a" font-size="13" text-anchor="middle">'
                     'No position recorded in this interval</text>')
    else:
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in (px((p["x"], p["y"])) for p in pts))
        parts.append(f'<polyline points="{line}" fill="none" stroke="#f0883e" stroke-width="3" '
                     f'stroke-linejoin="round" stroke-linecap="round" stroke-opacity="0.9"/>')
        last = None
        for p in pts:
            if last is None or p["ts"] - last >= LABEL_EVERY_S:
                x, y = px((p["x"], p["y"]))
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#f0883e"/>'
                             f'<text x="{x + 6:.1f}" y="{y - 6:.1f}" fill="#e6e8eb" font-size="10">{_hms(p["ts"])}</text>')
                last = p["ts"]
        (sx, sy), (ex, ey) = px((pts[0]["x"], pts[0]["y"])), px((pts[-1]["x"], pts[-1]["y"]))
        parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="7" fill="#2fbf71" stroke="#0b0c0e" stroke-width="2"/>'
                     f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="7" fill="#e5534b" stroke="#0b0c0e" stroke-width="2"/>')
    parts.append("</svg>")
    return "".join(parts)


def visit_lines(track: dict) -> list[str]:
    lines = []
    for v in track["visits"]:
        end = _hms(v["exit"]) if v["exit"] else "still there"
        dur = f' ({v["exit"] - v["enter"]:.0f} s)' if v["exit"] else ""
        lines.append(f'{_hms(v["enter"])} -> {end}  {v["label"]}{dur}')
    return lines or ["(no zone entered)"]


def summary_line(track: dict) -> str:
    n = len(track["points"])
    return (f'{_hms(track["start"])} - {_hms(track["end"])}: {n} estimated positions'
            + (f', from {track["points"][0].get("zone") or "no zone"} to {track["points"][-1].get("zone") or "no zone"}'
               if n else ""))


def render_html_section(track: dict, csv_href: str) -> str:
    items = "".join(f"<li>{escape(s)}</li>" for s in [summary_line(track), *visit_lines(track)])
    return ('<h2>Where they went</h2>'
            f'<div class="map">{render_svg(track)}</div>'
            '<p>Green dot: first position, red dot: last. The path is the smoothed estimate of where the motion was '
            '(display and forensics only); the zone list comes from the zone events.</p>'
            f'<ul>{items}</ul><p><a href="{escape(csv_href)}" download="path.csv">Download the path as CSV</a></p>')


def render_page(track: dict, title: str, css: str, footer: str) -> str:
    """Standalone HTML (the export file): map, zone list, and the CSV embedded as a download link."""
    href = "data:text/csv;charset=utf-8," + quote(render_csv(track))
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>" + escape(title) + "</title><style>"
            + css + "</style></head><body><h1>" + escape(title) + "</h1>"
            + render_html_section(track, href) + f"<hr><p>{escape(footer)}</p></body></html>")
