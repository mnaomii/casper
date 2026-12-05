"""Network isolation of the desk laptop via Windows Firewall (card C1.5, contract §12.2, §17).

Order is what keeps the laptop reachable: save the firewall state, enable the firewall, allow
the SOC, and only then block all other outbound traffic. If the SOC is not reachable afterwards
the change is rolled back automatically.

Every value placed in a PowerShell script is either a validated IP address or one of a few
whitelisted words, so nothing from the state file or the command args reaches PowerShell raw.
"""

from __future__ import annotations

import base64
import datetime as _dt
import ipaddress
import json
import logging
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("agent.isolation")

if str(Path(__file__).resolve().parent) not in sys.path:  # flat agent modules (`import procctl`)
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import procctl  # noqa: E402

STATE_PATH = Path(__file__).resolve().parent / "state.json"  # runtime file, never committed
PROFILES = ("Domain", "Private", "Public")
FAILSAFE_RETRY_S = 60.0  # wait before retrying a failsafe release that failed
ENABLED_VALUES = {"True", "False"}
ACTION_VALUES = {"Allow", "Block", "NotConfigured"}
SOC_PORT = 8000
DEFAULT_PROBE_IP = "1.1.1.1"
PROBE_PORT = 443

READ_STATE_PS = (
    "Get-NetFirewallProfile -Profile Domain,Private,Public | Select-Object Name,"
    "@{n='Enabled';e={[string]$_.Enabled}},"
    "@{n='DefaultOutboundAction';e={[string]$_.DefaultOutboundAction}} | ConvertTo-Json -Compress"
)
VERIFY_RELEASE_PS = "\n".join([
    "Get-NetFirewallProfile -Profile Domain,Private,Public | Select-Object Name,"
    "@{n='DefaultOutboundAction';e={[string]$_.DefaultOutboundAction}} | ConvertTo-Json -Compress",
    "(Get-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue | Measure-Object).Count",
])
WARM_UP_PS = "\n".join([  # read-only: loads the module and compiles what isolate/release run later
    "Import-Module NetSecurity",
    "Get-Command Set-NetFirewallProfile, New-NetFirewallRule, Remove-NetFirewallRule | Out-Null",
    READ_STATE_PS + " | Out-Null",
    VERIFY_RELEASE_PS.replace("\n", " | Out-Null\n") + " | Out-Null",
])


def run_ps(script: str, timeout: float = 20.0) -> tuple[int, str, str]:
    """Run one PowerShell script; (returncode, stdout, stderr). Never raises."""
    if sys.platform != "win32":
        return 127, "", "powershell not available"
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return 127, "", "powershell not available"
    except subprocess.TimeoutExpired:
        return 124, "", f"powershell timed out after {timeout:.0f} s"
    return p.returncode, p.stdout or "", p.stderr or ""


class PsWorker:
    """One warm ``powershell.exe`` that runs the firewall scripts; same call shape as :func:`run_ps`.

    A fresh powershell.exe plus the NetSecurity module takes 2-5 s on a laptop, and isolate/release
    used two of them, so the result missed the backend's 5 s ``cmd_result`` deadline (contract §12.2)
    and the dashboard showed ``response.failed`` for a laptop that was in fact isolated (C1.12).
    Each script is sent as one base64 line; the answer is one marker line with rc, stdout and the
    error text (base64). A dead or stuck worker is killed and replaced on the next call.
    """

    MARK = "__BVL_PS_DONE__"

    def __init__(self, argv: list[str] | None = None) -> None:
        self.argv = argv or ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                             "-Command", "-"]
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._lines: queue.Queue | None = None

    # ---------------------------------------------------------------- process
    def _alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self) -> bool:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, encoding="ascii", errors="replace",
                                    creationflags=flags)
        except OSError:
            return False
        lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._pump, args=(proc.stdout, lines), name="ps-worker-out", daemon=True).start()
        self._proc, self._lines = proc, lines
        return True

    @staticmethod
    def _pump(stream, lines: queue.Queue) -> None:
        try:
            for line in stream:
                lines.put(line)
        except (OSError, ValueError):
            pass
        lines.put(None)  # end of stream

    def _kill(self) -> None:
        proc, self._proc, self._lines = self._proc, None, None
        if proc is not None:
            try:
                proc.kill()
            except OSError:
                pass

    def close(self) -> None:
        with self._lock:
            self._kill()

    # ------------------------------------------------------------------- run
    def _wrap(self, script: str) -> str:
        b64 = base64.b64encode(script.encode("utf-8")).decode("ascii")
        enc = "[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]{}))"
        return ("$Error.Clear(); $__rc = 0; $__o = ''; "
                f"$__s = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{b64}')); "
                "try { $__o = & ([scriptblock]::Create($__s)) | Out-String -Width 4096 } catch { $__rc = 1 }; "
                "$__e = ($Error | ForEach-Object { $_.ToString() }) -join [char]10; "
                f"[Console]::Out.WriteLine('{self.MARK} ' + $__rc + ' ' + {enc.format('$__o')} + ' ' + "
                f"{enc.format('$__e')}); [Console]::Out.Flush()\n")

    def __call__(self, script: str, timeout: float = 20.0) -> tuple[int, str, str]:
        if sys.platform != "win32":
            return run_ps(script, timeout)
        with self._lock:
            if not self._alive():
                self._kill()
                if not self._start():
                    return run_ps(script, timeout)
            try:
                self._proc.stdin.write(self._wrap(script))
                self._proc.stdin.flush()
            except (OSError, ValueError):
                self._kill()
                return run_ps(script, timeout)  # nothing ran yet: a one-shot powershell is safe
            deadline = time.monotonic() + timeout
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    self._kill()
                    return 124, "", f"powershell timed out after {timeout:.0f} s"
                try:
                    line = self._lines.get(timeout=left)
                except queue.Empty:
                    continue
                if line is None:
                    self._kill()
                    return 1, "", "powershell worker exited"
                if line.startswith(self.MARK):
                    return self._parse(line)

    def _parse(self, line: str) -> tuple[int, str, str]:
        parts = line.strip().split(" ")
        try:
            rc = int(parts[1])
            out = base64.b64decode(parts[2]).decode("utf-8", "replace") if len(parts) > 2 else ""
            err = base64.b64decode(parts[3]).decode("utf-8", "replace") if len(parts) > 3 else ""
        except (IndexError, ValueError):
            return 1, "", "unreadable powershell worker answer"
        return rc, out, err

    def warm_up(self) -> None:
        """Start the worker and run every read-only cmdlet once (the first use of each costs 2-4 s),
        so the first isolate is fast too. Nothing is changed: the laptop may already be isolated."""
        rc, _out, err = self(WARM_UP_PS, timeout=60.0)
        if rc != 0:
            log.warning("powershell worker warm-up failed: %s", _first_line(rc, err))


def tcp_reachable(ip: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def _first_line(rc: int, stderr: str) -> str:
    lines = [ln.strip() for ln in (stderr or "").splitlines() if ln.strip()]
    return lines[0] if lines else f"exit code {rc}"


def parse_profiles(stdout: str) -> list[dict] | None:
    """Parse + validate the READ_STATE_PS output; None when anything is off."""
    try:
        data = json.loads(stdout)
    except (TypeError, ValueError):
        return None
    if isinstance(data, dict):  # ConvertTo-Json gives a bare object for a single profile
        data = [data]
    if not isinstance(data, list) or not data:
        return None
    out, seen = [], set()
    for item in data:
        if not isinstance(item, dict):
            return None
        name, enabled, action = item.get("Name"), item.get("Enabled"), item.get("DefaultOutboundAction")
        if name not in PROFILES or name in seen or enabled not in ENABLED_VALUES or action not in ACTION_VALUES:
            return None
        seen.add(name)
        out.append({"Name": name, "Enabled": enabled, "DefaultOutboundAction": action})
    return out


def restore_script(profiles: list[dict]) -> tuple[str, list[str]]:
    """PS script putting the saved profile values back, then removing the BVL rules (last).

    Values are re-checked against the whitelists; a bad entry becomes Enabled True / Allow and
    is listed in the returned notes.
    """
    lines, notes = ["$ErrorActionPreference='Continue'"], []
    for item in profiles if isinstance(profiles, list) else []:
        if not isinstance(item, dict) or item.get("Name") not in PROFILES:
            notes.append("ignored an invalid saved profile entry")
            continue
        name = item["Name"]
        enabled, action = item.get("Enabled"), item.get("DefaultOutboundAction")
        if enabled not in ENABLED_VALUES or action not in ACTION_VALUES:
            enabled, action = "True", "Allow"
            notes.append(f"{name}: invalid saved value replaced by Enabled True / Allow")
        lines.append(f"Set-NetFirewallProfile -Profile {name} -Enabled {enabled} -DefaultOutboundAction {action}")
    lines.append("Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue")
    return "\n".join(lines), notes


class Isolation:
    def __init__(self, soc_ip: str, state_path: Path = STATE_PATH, runner=run_ps, probe=tcp_reachable,
                 clock=time.time, host: str = "") -> None:
        self.soc_ip = str(ipaddress.IPv4Address(str(soc_ip).strip()))  # ValueError on anything else
        self.state_path = Path(state_path)
        self.runner = runner
        self.probe = probe
        self.clock = clock
        self.host = host
        self._lock = threading.RLock()  # isolate / release / failsafe never interleave
        self._failsafe_retry_at = 0.0

    # ------------------------------------------------------------ state file
    def _read_state(self) -> dict:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_state(self, state: dict) -> None:
        tmp = self.state_path.with_name(self.state_path.name + ".tmp")
        tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")  # no BOM
        os.replace(tmp, self.state_path)

    def is_isolated(self) -> bool:
        return self._read_state().get("isolated_at") is not None

    def _clear_isolation_state(self) -> None:
        state = self._read_state()
        state.pop("firewall_profiles", None)
        state.pop("isolated_at", None)
        self._write_state(state)

    def _rollback(self) -> bool:
        """Put the saved profiles back and drop the BVL rule; clears the state on success."""
        script, _notes = restore_script(self._read_state().get("firewall_profiles", []))
        rc, _out, _err = self.runner(script)
        if rc == 0:
            self._clear_isolation_state()
            return True
        return False

    def _rollback_text(self) -> str:
        return "rolled back" if self._rollback() else "rollback FAILED, run agent\\release.ps1"

    # --------------------------------------------------------------- isolate
    def isolate(self, args: dict) -> tuple[bool, str]:
        with self._lock:
            return self._isolate(args)

    def _isolate(self, args: dict) -> tuple[bool, str]:
        args = args if isinstance(args, dict) else {}
        state = self._read_state()
        if state.get("isolated_at") is not None:
            try:
                since = _dt.datetime.fromtimestamp(float(state["isolated_at"])).isoformat(timespec="seconds")
            except (TypeError, ValueError, OverflowError, OSError):
                since = str(state["isolated_at"])
            return True, f"already isolated since {since}"
        try:
            probe_ip = str(ipaddress.ip_address(str(args.get("probe_ip", DEFAULT_PROBE_IP)).strip()))
        except ValueError:
            return False, "invalid probe_ip"

        # 1. save the current state BEFORE changing anything
        rc, out, err = self.runner(READ_STATE_PS)
        profiles = parse_profiles(out) if rc == 0 else None
        if profiles is None:
            why = _first_line(rc, err) if rc != 0 else "unexpected output"
            return False, f"cannot read firewall state: {why}"
        state["firewall_profiles"] = profiles
        state["isolated_at"] = self.clock()
        self._write_state(state)

        # 2. enable firewall, allow the SOC first, then block everything else
        change = "\n".join([
            "$ErrorActionPreference='Stop'",
            "Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True",
            "Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue",
            f"New-NetFirewallRule -DisplayName 'BVL-allow-soc' -Group 'BVL' -Direction Outbound "
            f"-RemoteAddress {self.soc_ip} -Action Allow -Profile Any | Out-Null",
            "Set-NetFirewallProfile -Profile Domain,Private,Public -DefaultOutboundAction Block",
        ])
        rc, _out, err = self.runner(change)
        if rc != 0:
            return False, f"isolate failed: {_first_line(rc, err)}; {self._rollback_text()}"

        # 3. verify
        soc = bool(self.probe(self.soc_ip, SOC_PORT))
        internet = bool(self.probe(probe_ip, PROBE_PORT))
        if not soc:
            self._rollback_text()
            return False, f"isolation rolled back: SOC {self.soc_ip}:{SOC_PORT} unreachable after the change"
        return True, f"isolated: SOC reachable={soc}, internet reachable={internet} (probe {probe_ip}:{PROBE_PORT})"

    # --------------------------------------------------------------- release
    def _resume_suspended(self) -> list[int]:
        resumed = []
        for pid in sorted(procctl.SUSPENDED):
            if procctl.resume_pid(pid)[0]:
                resumed.append(pid)
        return resumed

    @staticmethod
    def _verify_release(stdout: str, expected: dict[str, str]) -> list[str]:
        """Compare VERIFY_RELEASE_PS output with the restored actions; list of differences."""
        lines = [ln.strip() for ln in (stdout or "").splitlines() if ln.strip()]
        if len(lines) < 2:
            return ["cannot read firewall state after release"]
        problems = []
        try:
            count = int(lines[-1])
        except ValueError:
            count = -1
        try:
            data = json.loads("".join(lines[:-1]))
        except ValueError:
            data = None
        if isinstance(data, dict):
            data = [data]
        actual = {}
        for item in data if isinstance(data, list) else []:
            if isinstance(item, dict):
                actual[item.get("Name")] = item.get("DefaultOutboundAction")
        for name, want in expected.items():
            got = actual.get(name)
            if got != want:
                problems.append(f"{name}={got} (expected {want})")
        if count != 0:
            problems.append(f"{count if count >= 0 else 'unknown number of'} BVL rule(s) left")
        return problems

    def release(self, args: dict) -> tuple[bool, str]:
        """Restore the saved firewall state (card C1.6). Idempotent; only depends on state.json."""
        with self._lock:
            return self._release(args)

    def _release(self, args: dict) -> tuple[bool, str]:
        args = args if isinstance(args, dict) else {}
        resume = args.get("resume_suspended") is True
        state = self._read_state()
        saved = state.get("firewall_profiles")
        if not saved and state.get("isolated_at") is None:
            resumed = self._resume_suspended() if resume else []
            return True, "not isolated (nothing to release)" + (f", resumed pids {resumed}" if resumed else "")

        notes = []
        if not isinstance(saved, list) or not saved:
            saved = [{"Name": p, "Enabled": "True", "DefaultOutboundAction": "Allow"} for p in PROFILES]
            notes.append("no saved firewall state: used Enabled True / Allow")
        script, more = restore_script(saved)
        notes += more
        expected = {}
        for line in script.splitlines():  # the actions actually written by the restore script
            if line.startswith("Set-NetFirewallProfile -Profile "):
                words = line.split()
                expected[words[2]] = words[-1]

        self.runner(script)  # $ErrorActionPreference='Continue': the verification below decides
        rc, out, err = self.runner(VERIFY_RELEASE_PS)
        problems = self._verify_release(out, expected) if rc == 0 else [f"verify failed: {_first_line(rc, err)}"]
        if problems:
            return False, f"release incomplete: {', '.join(problems)}; run agent\\release.ps1"

        self._clear_isolation_state()
        resumed = self._resume_suspended() if resume else []
        detail = "released: " + " ".join(f"{n}={a}" for n, a in expected.items()) + ", BVL rules removed"
        if notes:
            detail += f" ({'; '.join(notes)})"
        if resumed:
            detail += f", resumed pids {resumed}"
        return True, detail

    # -------------------------------------------------------------- failsafe
    def failsafe_tick(self, failsafe_min: float, emit) -> None:
        """Auto-release an isolation older than failsafe_min minutes (card C1.7, contract §17).

        Based on isolated_at in state.json, so it also fires after an agent restart.
        """
        with self._lock:
            isolated_at = self._read_state().get("isolated_at")
            if isolated_at is None:
                return
            now = self.clock()
            try:
                age = now - float(isolated_at)
            except (TypeError, ValueError):
                age = float("inf")  # unreadable timestamp: release rather than strand the laptop
            if age < float(failsafe_min) * 60 or now < self._failsafe_retry_at:
                return
            log.warning("FAILSAFE: isolation older than %g min, releasing", failsafe_min)
            ok, detail = self._release({"resume_suspended": True})
            self._failsafe_retry_at = 0.0 if ok else now + FAILSAFE_RETRY_S
        emit({
            "type": "response.release", "severity": "info" if ok else "medium", "layer": "response",
            "title": f"Failsafe released {self.host} after {failsafe_min:g} min",
            "data": {"host": self.host, "ok": ok, "detail": detail, "cmd_id": None, "by": "failsafe",
                     "csf": ["RC.RP"]},
        })
