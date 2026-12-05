"""Incident report (B3.1): Detect -> Respond -> Recover for one alert, as markdown or printable HTML."""
import re
import time
from html import escape

from bvl.core import track_report as tr
from bvl.core.config import load_yaml

try:
    from bvl import csf as _csf
except ImportError:  # D6.2 not merged yet: titles stay empty
    _csf = None

ID_RE = re.compile(r"^e_[0-9a-f]{12}$")
FOOTER = "Generated automatically by Body-vs-Logs. CSF: RS.AN-03, RS.CO."
HEADINGS = ("Summary", "Detect", "Respond", "Recover", "NIST CSF 2.0")


def _hms(ts) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


def _line(e: dict) -> str:
    return f"{_hms(e['ts'])}  {e['type']}  {e['title']}"


def build_report(rt, alert_id: str) -> dict | None:
    if not isinstance(alert_id, str) or not ID_RE.match(alert_id):
        return None
    alert = rt.bus.get(alert_id)
    if alert is None or not alert["type"].startswith("alert."):
        return None
    everything = rt.bus.since(0, 10**6)

    def same(e):  # host, else zone, else any
        if alert.get("host"):
            return e.get("host") == alert["host"]
        if alert.get("zone"):
            return e.get("zone") == alert["zone"]
        return True

    ids = set(alert.get("related") or [])
    detect = sorted([e for e in everything if e["id"] in ids] + [alert], key=lambda e: e["ts"])
    respond = [e for e in everything if e["type"].startswith("response.")
               and abs(e["ts"] - alert["ts"]) <= 60 and same(e)]
    recover = [e for e in everything if e["type"] in ("response.release", "sensing.calibrated")
               and alert["ts"] < e["ts"] <= alert["ts"] + 600 and same(e)]
    csf_ids = []
    for e in [alert, *respond, *recover]:
        for i in e.get("data", {}).get("csf") or []:
            if i not in csf_ids:
                csf_ids.append(i)
    subs = getattr(_csf, "SUBCATEGORIES", {})
    room = (load_yaml("room", rt.root).get("room") or {}).get("name", "Demo Lab")
    track = tr.build_track(rt, *tr.episode_window(alert, detect, everything, rt.clock()))   # A1.16
    return {
        "track": track,
        "alert": alert,
        "summary": f'{alert["type"]} ({alert["severity"]}) at {_hms(alert["ts"])} in room "{room}"',
        "detect": detect, "respond": respond, "recover": recover,
        "csf": [{"id": i, "title": subs.get(i, "")} for i in csf_ids],
        "generated_at": rt.clock(),
    }


def _sections(r: dict) -> list[tuple[str, list[str]]]:
    ev = lambda es: [_line(e) for e in es] or ["(none)"]  # noqa: E731
    return [("Summary", [r["summary"], r["alert"]["data"].get("explanation", "")]),
            ("Detect", ev(r["detect"])), ("Respond", ev(r["respond"])), ("Recover", ev(r["recover"])),
            ("NIST CSF 2.0", [f'{c["id"]} {c["title"]}'.strip() for c in r["csf"]] or ["(none)"])]


def render_md(r: dict) -> str:
    out = [f'# Incident report: {r["alert"]["title"]}', ""]
    for name, lines in _sections(r):
        out += [f"## {name}", "", *[f"- {s}" if name != "Summary" else s for s in lines if s], ""]
    if r.get("track"):   # A1.16
        t = r["track"]
        out += ["## Where they went", "", f"- {tr.summary_line(t)}", *[f"- {s}" for s in tr.visit_lines(t)],
                f'- Path as CSV: /api/report/{r["alert"]["id"]}?format=csv', ""]
    return "\n".join([*out, FOOTER, ""])


def render_csv(r: dict) -> str | None:
    return tr.render_csv(r["track"]) if r.get("track") else None


# Ink palette (dashboard/style.css) on screen; plain black on white when printed.
_CSS = (
    "body{margin:2rem auto;max-width:48rem;padding:0 1rem;background:#0b0c0e;color:#e6e8eb;"
    "font:15px/1.55 'Segoe UI',system-ui,sans-serif}"
    "h1{font-size:22px;font-weight:600;margin:0 0 1rem}"
    "h2{font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:#8b919a;margin:1.6rem 0 .4rem}"
    "ul{margin:0;padding:0;list-style:none;background:#121417;border:1px solid #262a30;border-radius:12px}"
    "li{white-space:pre-wrap;padding:8px 14px;border-top:1px solid #262a30}li:first-child{border-top:0}"
    "hr{border:0;border-top:1px solid #262a30;margin:2rem 0 1rem}p{color:#8b919a;font-size:13px}"
    "a{color:#58a6ff}.map svg{display:block;max-width:100%;height:auto;margin:.4rem 0;background:#121417;"
    "border:1px solid #262a30;border-radius:12px}"
    "@media print{body{margin:0;max-width:none;background:#fff;color:#000}"
    "ul{background:none;border-color:#ccc}li{border-color:#ccc}h2,p{color:#444}.map svg{background:#fff}}"
)
CSS = _CSS      # A1.16: the path export page uses the same look


def render_html(r: dict) -> str:
    body = [f'<h1>Incident report: {escape(r["alert"]["title"])}</h1>']
    for name, lines in _sections(r):
        items = "".join(f"<li>{escape(s)}</li>" for s in lines if s)
        body.append(f"<h2>{name}</h2><ul>{items}</ul>")
    if r.get("track"):   # A1.16
        body.append(tr.render_html_section(r["track"], f'/api/report/{r["alert"]["id"]}?format=csv'))
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>Incident report</title><style>"
            + _CSS + "</style></head><body>"
            + "".join(body) + f"<hr><p>{escape(FOOTER)}</p></body></html>")
