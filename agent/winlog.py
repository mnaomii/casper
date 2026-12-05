"""Windows Security log reader (card C1.10, contract §11.2).

Reads logon events (4624 success, 4625 failure) and, when the audit policy records them,
lock/unlock (4800/4801) through PowerShell ``Get-WinEvent`` (no pywin32 dependency).
Field values come from the event XML's named ``EventData`` items (``TargetUserName``,
``LogonType``), not from the localized ``Message`` text or a fixed ``Properties`` index.

Needs an elevated agent; without rights it reports "no new events" (logged once).
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import subprocess
import sys

log = logging.getLogger("agent.winlog")

EVENT_IDS = (4624, 4625, 4800, 4801)
INTERACTIVE_LOGON_TYPES = {2, 7, 10, 11}  # 2=interactive, 7=unlock, 10=RDP, 11=cached

READ_PS = r"""
$ErrorActionPreference = 'Stop'
$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  # without rights Windows answers "no events found" instead of access denied: say it plainly
  [Console]::Error.WriteLine('not elevated: the Security log is not readable'); exit 5
}
try {
  $events = Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4625,4800,4801} -MaxEvents 200
} catch {
  if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') { Write-Output '[]'; exit 0 }
  [Console]::Error.WriteLine($_.Exception.Message); exit 5
}
$rows = foreach ($e in $events) {
  $d = @{}
  foreach ($item in ([xml]$e.ToXml()).Event.EventData.Data) { $d[[string]$item.Name] = [string]$item.'#text' }
  [pscustomobject]@{
    RecordId = $e.RecordId; Id = $e.Id
    TimeCreated = $e.TimeCreated.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fff') + '+00:00'
    TargetUserName = $d['TargetUserName']; LogonType = $d['LogonType']
  }
}
ConvertTo-Json -InputObject @($rows) -Compress
"""

_warned: set[str] = set()


def _warn_once(key: str, msg: str, *args) -> None:
    if key not in _warned:
        _warned.add(key)
        log.warning(msg, *args)


def _int_or_none(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def parse_events(stdout: str, last_record_id: int | None) -> tuple[list[dict], int | None]:
    """Parse READ_PS output: events newer than last_record_id, oldest first, + highest RecordId."""
    try:
        data = json.loads(stdout or "[]")
    except ValueError:
        _warn_once("json", "unexpected Get-WinEvent output; ignoring it")
        return [], last_record_id
    if isinstance(data, dict):
        data = [data]
    out, newest = [], last_record_id
    for row in data if isinstance(data, list) else []:
        if not isinstance(row, dict):
            continue
        rid, eid = _int_or_none(row.get("RecordId")), _int_or_none(row.get("Id"))
        if rid is None or eid not in EVENT_IDS:
            continue
        if newest is None or rid > newest:
            newest = rid
        if last_record_id is not None and rid <= last_record_id:
            continue
        try:
            ts = _dt.datetime.fromisoformat(str(row.get("TimeCreated"))).timestamp()
        except ValueError:
            ts = 0.0
        user = row.get("TargetUserName")
        user = str(user) if user and user != "-" else None
        out.append({"event_id": eid, "record_id": rid, "time_created": ts,
                    "logon_type": _int_or_none(row.get("LogonType")), "target_user": user})
    out.sort(key=lambda e: e["record_id"])
    return out, newest


def read_new_security_events(last_record_id: int | None) -> tuple[list[dict], int | None]:
    if sys.platform != "win32":
        _warn_once("os", "Windows Security log not available on this OS")
        return [], last_record_id
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-Command", READ_PS], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _warn_once("run", "cannot read the Security log: %s", exc)
        return [], last_record_id
    if p.returncode != 0:
        first = next((ln.strip() for ln in (p.stderr or "").splitlines() if ln.strip()), f"exit {p.returncode}")
        _warn_once("denied", "cannot read the Security log (needs an elevated agent): %s", first)
        return [], last_record_id
    return parse_events(p.stdout, last_record_id)


class WinSecurityLogMonitor:
    """Turn new Security-log events into agent events. tick() every 2 s.

    The first successful read only sets the starting point: logons that happened before the
    agent started are never reported (the backend would stamp them with the current time).
    """

    def __init__(self, host: str, user: str, emit, reader=read_new_security_events) -> None:
        self.host = host
        self.user = user
        self.emit = emit
        self.reader = reader
        self.last_record_id: int | None = None
        self._started = False

    def tick(self) -> None:
        events, newest = self.reader(self.last_record_id)
        if not self._started:
            if newest is not None or events:
                self._started = True
                self.last_record_id = newest
            return
        self.last_record_id = newest
        for ev in events:
            self._handle(ev)

    def _handle(self, ev: dict) -> None:
        eid, user, lt = ev.get("event_id"), ev.get("target_user"), ev.get("logon_type")
        if eid == 4625:
            self.emit({"type": "auth.attempt", "severity": "low", "title": f"Windows logon failed for {user or '?'}",
                       "data": {"user": user, "source_ip": None, "kind": "windows", "password_ok": False,
                                "event_id": 4625, "logon_type": lt}})
        elif eid == 4624 and lt in INTERACTIVE_LOGON_TYPES:
            self.emit({"type": "auth.attempt", "severity": "info",
                       "title": f"Windows logon for {user}" + (" (RDP)" if lt == 10 else ""),
                       "data": {"user": user, "source_ip": None, "kind": "windows", "password_ok": True,
                                "event_id": 4624, "logon_type": lt}})
        elif eid in (4800, 4801):
            # Only present when the "Other Logon/Logoff Events" audit policy is on. Confirmation only:
            # C1.3's session monitor still emits its own auth.lock/auth.unlock (both may show).
            locked = eid == 4800
            self.emit({"type": "auth.lock" if locked else "auth.unlock", "severity": "info",
                       "title": "Windows audit confirms lock" if locked else "Windows audit confirms unlock",
                       "data": {"user": user or self.user, "by": "user", "event_id": eid, "source": "audit"}})
