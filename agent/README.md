# BVL desk agent (DESK-01)

Endpoint agent for Body-vs-Logs: it reports session/USB/network events from DESK-01 to the backend and executes the backend's response commands (lock, isolate, release, suspend, resume).

## Setup (once, on DESK-01)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r agent\requirements.txt
```

Copy `.env.example` to `.env` in the repo root and fill `BVL_TOKEN` (same value as on the SOC laptop). Never commit `.env`.

## Run

The agent must run in an **elevated PowerShell inside the logged-in user's session** (lock and firewall changes need both). It is NOT a service and must not run as SYSTEM or a Scheduled Task.

```powershell
Start-Process powershell -Verb RunAs
# in the new elevated window:
cd <repo>
.venv\Scripts\python.exe agent\desk_agent.py            # uses agent\agent.yaml
.venv\Scripts\python.exe agent\desk_agent.py --config agent\agent.local.yaml
```

Exit code 2 with `BVL_TOKEN missing (set it in .env)` means the token is not set.

## Run against the fake backend (no SOC needed)

Terminal 1 (fake backend from card C1.9):

```powershell
py agent\tests\fake_backend.py --port 8000 --token test-token
```

Terminal 2: copy `agent\agent.yaml` to `agent\agent.local.yaml` (do not commit it), set `backend_ws: ws://127.0.0.1:8000/ws/agent`, then:

```powershell
$env:BVL_TOKEN="test-token"
py agent\desk_agent.py --config agent\agent.local.yaml
```

Send a command from a third terminal:

```powershell
curl.exe -s -X POST http://127.0.0.1:8000/fake/cmd -H "Content-Type: application/json" -d "{\"host\":\"DESK-01\",\"cmd\":\"lock\"}"
curl.exe -s http://127.0.0.1:8000/fake/log
```

## Protocol (contract §12.2)

Agent -> backend: `hello` (first), `ping` every 5 s, `event`, `cmd_result`. Backend -> agent: `welcome`, `pong`, `cmd`. A bad token closes the socket with code 4401; the agent logs `backend rejected the token (4401)` and keeps retrying with backoff 1, 2, 4, 8, 10, 10 ... s. Handlers must answer within about 4 s (the backend times out after 5 s).

## Commands

| Command | Args | Card | What it does |
|---|---|---|---|
| `lock` | none | C1.2 | `LockWorkStation()`; locks the Windows session (scenarios 3, 4). Sets `last_lock_cmd_ts` on success |

## Events

| Type | Card | When |
|---|---|---|
| `auth.lock` | C1.3 | lock screen appeared (`LogonUI.exe` running for >= 1 s); `data.by` = `bvl` if our `lock` command caused it (within 4 s), else `user` |
| `auth.unlock` | C1.3 | lock screen gone for >= 1 s; `data.user` = `agent.yaml` `user` |
| `net.upload_spike` | C1.8 | host upload above `exfil.min_rate_bps` for `exfil.sustain_s` to a destination NOT in the upload allowlist; names the process (pid, exe, remote ip/port, rate, bytes since the spike began). At most once per 10 s per pid |

## Config keys (`agent/agent.yaml`)

| Key | Default | Meaning |
|---|---|---|
| `backend_ws` | (required) | backend WebSocket URL, `ws://<soc>:8000/ws/agent` |
| `soc_ip` | `192.168.43.10` | SOC address, always kept reachable when isolated |
| `host` | `DESK-01` | host name sent in `hello` and on every event |
| `user` | `ana` | Windows user of this desk (session events) |
| `token_env` | `BVL_TOKEN` | name of the env var / `.env` key holding the token |
| `isolation_failsafe_min` | `10` | auto-release isolation after this many minutes |
| `exfil.min_rate_bps` | `2000000` | upload rate (bytes/s) that counts as a spike |
| `exfil.sustain_s` | `3` | seconds the rate must stay above the threshold |
| `exfil.sample_s` | `1.0` | exfil sampling period |
| `modules` | `[usb_monitor]` | optional modules `agent/modules/<name>.py` |
| `module_cfg` | `{}` | per-module config |
| `windows_security_log` | `false` | read the Windows Security log (needs elevation) |

## Upload allowlist (`config/allowlist.yaml`, C1.8)

`upload_allowlist` lists destinations whose uploads never raise `net.upload_spike` (for example a backup to the SOC):

```yaml
upload_allowlist:
  - {name: "SOC / backup server", cidr: "192.168.43.10/32"}
  - {name: "Microsoft update", domains: ["*.windowsupdate.com", "*.microsoft.com"]}
```

- `cidr`: any IPv4/IPv6 network.
- `domains`: resolved ONCE when the agent starts (never during sampling). A wildcard `*.x.com` is approximated by the addresses of `x.com` itself; CDN addresses can differ, so prefer `cidr` for anything important. Restart the agent after editing the file.
- Missing file: a WARNING is logged and every destination is untrusted.

## Modules (C1.11)

Optional modules live in `agent/modules/<name>.py` and are enabled by listing `<name>` in `agent.yaml` `modules:` (config per module in `module_cfg: {<name>: {...}}`). Each file must define `MODULE = <ClassName>`; the agent creates `MODULE(host, cfg, emit)`, calls `tick()` every 1.0 s (must return within 100 ms; slower ticks are logged, exceptions are logged and never stop the agent) and registers the commands returned by `commands()` (a name that clashes with a built-in command is ignored with a WARNING). Optional base class: `from modules.base import AgentModule`. A module that fails to import or to start is skipped with an ERROR log line; the agent keeps running.
