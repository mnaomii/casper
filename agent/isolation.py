"""Network isolation of the desk laptop via Windows Firewall (card C1.5, contract §12.2, §17).

Order is what keeps the laptop reachable: save the firewall state, enable the firewall, allow
the SOC, and only then block all other outbound traffic. If the SOC is not reachable afterwards
the change is rolled back automatically.

Every value placed in a PowerShell script is either a validated IP address or one of a few
whitelisted words, so nothing from the state file or the command args reaches PowerShell raw.
"""

from __future__ import annotations

import datetime as _dt
import ipaddress
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

STATE_PATH = Path(__file__).resolve().parent / "state.json"  # runtime file, never committed
PROFILES = ("Domain", "Private", "Public")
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
                 clock=time.time) -> None:
        self.soc_ip = str(ipaddress.IPv4Address(str(soc_ip).strip()))  # ValueError on anything else
        self.state_path = Path(state_path)
        self.runner = runner
        self.probe = probe
        self.clock = clock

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

    def release(self, args: dict) -> tuple[bool, str]:  # card C1.6
        raise NotImplementedError("release is card C1.6")
