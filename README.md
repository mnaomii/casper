# polihack-v20

Repository for PoliHack v20 [Cybersecurity] - KaliMera.

**Body-vs-Logs.** Four ESP32 boards at the corners of a square "room" exchange ESP-NOW packets and record Wi-Fi CSI, so we know roughly which zone people are in and when someone walks through the door. A Python backend cross-checks that physical picture against digital and radio events (badge swipes, logins, USB insertions, uploads, deauth frames, rogue APs). When the room disagrees with the logs, the system raises alerts or blocks (locks a session, denies a login, isolates a computer).

Plan, contract and task cards: [`docs/`](docs/). Git workflow: [`docs/WORKFLOW.md`](docs/WORKFLOW.md).

## Setup

Python 3.12. Windows:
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

Backend, Windows:
```powershell
.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000
```
Linux/macOS:
```bash
.venv/bin/python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000
```

## Tests

From the repo root: `pytest`

Before every PR run `tools/check.ps1` / `tools/check.sh`: the same checks as CI (pytest, ruff, dashboard). Needs `pip install ruff` once; node is optional locally. In a worktree, point it at the main checkout's venv: `$env:PYTHON="..\..\polihack-v20\.venv\Scripts\python.exe"` (bash: `PYTHON=../../polihack-v20/.venv/bin/python`).

## Team
- Injineru de Sistem : [@Cosma06](https://github.com/Cosma06)
- Tech Lead : [@mnaomii](https://github.com/mnaomii)
- [@MatenciucSebastian](https://github.com/MatenciucSebastian)
- Team leader: [@MogaVlad](https://github.com/MogaVlad)
