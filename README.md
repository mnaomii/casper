# polihack-v20

[![CI](https://github.com/mnaomii/polihack-v20/actions/workflows/ci.yml/badge.svg)](https://github.com/mnaomii/polihack-v20/actions/workflows/ci.yml)

**Body-vs-Logs.** Four ESP32 boards at the corners of a square "room" exchange ESP-NOW packets and record Wi-Fi CSI, so we know roughly which zone people are in and when someone walks through the door. A Python backend cross-checks that physical picture against digital and radio events (badge swipes, logins, USB insertions, uploads, deauth frames, rogue APs). When the room disagrees with the logs, the system raises alerts or blocks (locks a session, denies a login, isolates a computer).

Plan, contract and task cards: [`docs/`](docs/). Git workflow: [`docs/WORKFLOW.md`](docs/WORKFLOW.md).

## Setup

Clone the repo, then use Python 3.12. Windows:
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```
Linux/macOS:
```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env` and fill both values with 32 random hex chars. **Never commit `.env`.**
- Windows: `py -c "import secrets;print(secrets.token_hex(16))"`
- Linux/macOS: `python3 -c "import secrets;print(secrets.token_hex(16))"`

Run it once for `BVL_TOKEN` and once for `BVL_SALT`.

## Run

Run these from the repo root. Each laptop needs its own `.env` (same `BVL_TOKEN` everywhere).

| Laptop | What | Command |
|---|---|---|
| SOC | Backend (API, dashboard, WebSockets) | `.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000` |
| SOC | CorpAI portal | `.venv\Scripts\python.exe -m uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100` |
| SOC | AP scanner | not on `main` yet (owner's docs: [`docs/04-ROLE-D-CYBER-PHYSICAL-RADIO.md`](docs/04-ROLE-D-CYBER-PHYSICAL-RADIO.md)) |
| DESK-01 | Desk agent, from an **elevated** PowerShell | `.venv\Scripts\python.exe agent\desk_agent.py` (setup: [`agent/README.md`](agent/README.md)) |
| ATTACKER | Attack tools in `tools\attack\` | owner's docs: [`docs/04-ROLE-D-CYBER-PHYSICAL-RADIO.md`](docs/04-ROLE-D-CYBER-PHYSICAL-RADIO.md) |

Linux/macOS backend (local dev only):
```bash
.venv/bin/python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000
```
Check it: `curl -s http://localhost:8000/api/health` returns `{"ok":true,"mode":"live"}`.

The ESP32s do not join the LAN. All laptops join the `BVL-Corp` hotspot. On the SOC laptop, open ports 8000 and 8100 once, from an elevated PowerShell (contract section 6.2):
```powershell
New-NetFirewallRule -DisplayName "BVL inbound" -Direction Inbound -Protocol TCP -LocalPort 8000,8100 -Action Allow -Profile Any
```
Remove it after the hackathon: `Remove-NetFirewallRule -DisplayName "BVL inbound"`.

### Start order

1. Backend.
2. Portal.
3. AP scanner (when it lands).
4. Desk agent.
5. Open `http://<soc_ip>:8000/` in a browser.
6. Preflight: `.\tools\preflight.ps1`, or open `http://<soc_ip>:8000/preflight.html`.

Shortcut for steps 1-3: `.\start_soc.ps1` from the repo root opens the backend and portal (and the AP scanner once it exists) in their own windows.

### Sim mode

Start the backend in sim mode by setting `BVL_START_MODE` first (default `live`):
```powershell
$env:BVL_START_MODE = "sim"
.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000
```
Or switch a running backend (`live`, `replay` or `sim`; `replay` also needs `"file"`, a path under `recordings/`):
```powershell
Invoke-RestMethod -Method Post -Uri "$BASE/api/control/mode" -Headers @{Authorization = "Bearer $BVL_TOKEN"} -ContentType "application/json" -Body '{"mode":"sim"}'
```
Open the dashboard with `?dev=1`.

### Inject a test event

The backend must be running and `.env` must hold `BVL_TOKEN`. Add `--dry-run` to only print the event.
```powershell
.venv\Scripts\python.exe tools\inject.py zone.enter --zone desk
.venv\Scripts\python.exe tools\inject.py zone.enter --zone desk --dry-run
```

## Tests

From the repo root: `pytest`

Before every PR run `tools/check.ps1` / `tools/check.sh`: the same checks as CI (pytest, ruff, dashboard). Needs `pip install ruff` once; node is optional locally. In a worktree, point it at the main checkout's venv: `$env:PYTHON="..\..\polihack-v20\.venv\Scripts\python.exe"` (bash: `PYTHON=../../polihack-v20/.venv/bin/python`).

## Security notes

- Demo-grade HTTP on an isolated LAN. The token is injected into the dashboard page.
- In production we would use TLS and mutual auth for the agents (contract section 17).
- The repo is public. Never commit `.env`, tokens or salts.

## Guardrails

Legal and safety rules for everyone: [contract section 18](docs/00-SHARED-CONTRACT.md).

## Team
- Injineru de Sistem : [@Cosma06](https://github.com/Cosma06)
- Tech Lead : [@mnaomii](https://github.com/mnaomii)
- [@MatenciucSebastian](https://github.com/MatenciucSebastian)
- Team leader: [@MogaVlad](https://github.com/MogaVlad)
