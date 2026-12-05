# Role B task cards: Platform engineer (backend core, rule engine, API, sim mode, dashboard, CI, integration)

> How to use: read `docs/00-SHARED-CONTRACT.md`, `docs/02-ROLE-B-PLATFORM.md` and the card you were given. Follow the pickup protocol in `docs/tasks/README.md`.
> One card = one issue = one PR. Git loop per `docs/WORKFLOW.md`: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>` (e.g. `12-B1.2-events`), PR with `Closes #<issue#>`, squash merge (R7). The contract wins over the role file; these cards win over both where they pick a concrete name or number.
> **B is the critical path.** Do the cards marked `C1` first, in index order. Do not start CI (B6.x) or dashboard polish before the C1 path is merged.

## Conventions used by every card

- **Python** 3.12, every module must import on Linux (R3). Tests live in `backend/tests/` (tools: `tools/tests/`). Run **plain `pytest`** from the repo root (root `pytest.ini`, created by B0.1).
- **Run the backend** (Windows): `.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000`. Linux/macOS: `.venv/bin/python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000`.
- **curl examples** assume (bash): `export BASE=http://localhost:8000` and `export BVL_TOKEN=$(grep '^BVL_TOKEN=' .env | cut -d= -f2)`. PowerShell: `$BASE="http://localhost:8000"; $BVL_TOKEN=(Select-String -Path .env -Pattern '^BVL_TOKEN=').Line.Split('=')[1]` and use `curl.exe`. Every write endpoint takes `-H "Authorization: Bearer $BVL_TOKEN"`.
- **Clock injection**: every class that needs time takes `clock: Callable[[], float] = time.time` so tests can fake time. Rules and the engine never call `time.time()` directly.
- **Event dicts** have exactly the keys of contract §11.1: `id, ts, source_ts, type, layer, severity, source, title, zone, host, data, related`.
- **Test helper** (created in B0.1): `backend/tests/conftest.py` sets `os.environ.setdefault("BVL_TOKEN","test-token")` and `os.environ.setdefault("BVL_SALT","test-salt")`. `pytest.ini` has `pythonpath = backend tools .` so `import bvl`, `import app`, `import inject` work.
- **Guarded imports**: B imports other roles' modules (`bvl.csf`, `bvl.sensing.engine`, `bvl.ingest.pipeline`, `bvl.rules.*`) inside `try/except ImportError` and logs one clear line (`logging.getLogger("bvl").warning("...")`). A missing module of A/C/D must never stop the backend from starting.
- **Dashboard rules** (all B2.x cards): plain HTML/CSS/JS ES modules, no npm, no CDN, no external URL. Dark background `#0b0f14`, text `#e8eef4`, body text >= 18 px, key numbers >= 28 px. Severity is always **colour + word/icon**, never colour alone. Layer colours (CSS vars in `style.css`): `--physical:#4fc3f7; --digital:#ba68c8; --radio:#ffb74d; --response:#81c784; --system:#90a4ae`. Severity colours: `--sev-critical:#ff1744; --sev-high:#ff5252; --sev-medium:#ffab40; --sev-low:#ffee58; --sev-info:#b0bec5`. Because dashboard JS files are ES modules, B2.1 adds `dashboard/package.json` = `{"type":"module"}` (so `node --check` and `node --test` treat `.js` as modules).
- **Dashboard acceptance without hardware**: start the backend (sim mode after B1.7c; before that the default mode is fine), open `http://localhost:8000/?dev=1`, then run `py tools\inject.py ...` (or the curl shown in the card) and check the DOM id named in the card (browser dev tools, `document.querySelector('#id')`).

## Index

| ID | Title | Priority | Size | Milestone | Depends on | Hardware? |
|---|---|---|---|---|---|---|
| B0.1 | Repo tree, requirements, `.env.example`, `.gitignore`, `pytest.ini`, config stubs (covers B0.1-B0.3) | must | M | C1 | none | no |
| B1.2 | `events.py`: `make_event`, `validate_event`, `complete_incoming` | must | S | C1 | B0.1 | no |
| B1.3 | `bus.py`: non-blocking event bus | must | M | C1 | B1.2 | no |
| B1.4 | `state.py`: `RoomState` (+ `extras`, `body_in`, sim zones) | must | M | C1 | B1.2 | no |
| B1.1 | `app.py` + `Runtime` + config loading + background tasks | must | M | C1 | B1.3, B1.4 | no |
| B1.7a | API part a: events, state, `/ws/ui`, token check, `/` with token | must | M | C1 | B1.1 | no |
| B1.9a | `tools/inject.py` (single events) | must | S | C1 | B1.7a | no |
| B2.1 | Dashboard skeleton, WebSocket client, timeline (covers B2.1, B2.2) | must | M | C1 | B1.7a, B1.9a | no |
| B1.6 | `agents.py`: `/ws/agent`, commands, `POST /api/control/lock` + `release` | must | L | C1 | B1.1, B1.7a | no (needs C's agent for the live check) |
| B6.1 | CI workflow `ci.yml` + job `test` | must | S | C2 | B1.2 | no |
| B6.2 | CI job `lint` (ruff) | must | S | C2 | B6.1 | no |
| B6.3 | CI job `dashboard` + `tools/ci/check_dashboard.py` | must | M | C2 | B6.1, B2.1 | no |
| B6.4 | `tools/check.sh` + `tools/check.ps1` (+ CI badge, branch protection) | must | S | C2 | B6.1, B6.2, B6.3 | no |
| B1.5 | `engine.py`: `Rule`, `RuleContext`, `Decision`, `RuleEngine`, auth merge | must | L | C2 | B1.3, B1.4, B1.6 | no |
| B1.10 | Body-check enrichment | must | S | C2 | B1.3, B1.4 | no |
| B1.7b | API part b: ingest, auth/check, control/*, config/room, csf | must | M | C2 | B1.5, B1.1 | no |
| B1.7c | API part c: mode switching (`live`/`replay`/`sim`) + `system.mode` | must | M | C2 | B1.7b | no |
| B4.1 | Guarded rule registration in `bvl/rules/__init__.py` | must | S | C2 | B1.5 | no |
| B1.9b | `sim.py` scripted scenarios + `POST /api/sim/scenario` + `inject.py --scenario` | must | M | C2 | B1.9a, B1.5, B1.7c | no |
| B1.8 | `recorder.py`: JSONL event log | must | M | C2 | B1.3 | no |
| B2.9 | Dev panel (`?dev=1`) | must | S | C2 | B1.9b, B2.1 | no |
| B2.3 | Floor map (SVG) | must | M | C2 | B1.7b, B2.1 | no |
| B2.4 | Alert card | must | M | C2 | B2.1, B1.7b | no |
| B2.5 | Top bar status | must | S | C2 | B2.1 | no |
| B4.2 | `README.md` run instructions + CI badge | must | S | C2 | B1.1, B6.1 | no |
| B4.4 | Integration log + checkpoint run | must | S | C2 | B1.9b | partly (HUMAN) |
| B2.6 | Controls bar | must | M | C3 | B2.1, B1.7b, B1.7c | no |
| B2.12 | Logs vs Body tab | must | M | C3 | B2.1, B1.10 | no |
| B2.13 | Highlight suspicious rows | must | S | C3 | B2.12 | no |
| B5.1 | Preflight backend: `GET /api/preflight` | must | M | C3 | B1.5, B1.6 | no |
| B5.2 | `tools/preflight.ps1` + `dashboard/preflight.html` | must | M | C3 | B5.1 | yes (Windows run) |
| B5.3 | Preflight + dashboard for ext transmitter nodes | must | S | C3 | B5.2, A1.14 | no |
| B6.5 | CI job `scenarios`: sim scenarios 1-5 | should | M | C3 | B1.9b, B6.1 | no |
| B6.6 | `tools/ci/check_contract.py` + job `contract` | should | M | C3 | B6.1 | no |
| B6.7 | CI job `secrets` (gitleaks, `.env` not tracked) | should | S | C3 | B6.1 | no |
| B6.8 | CI job `deps` (pins + pip-audit) | should | S | C3 | B6.1 | no |
| B6.9 | CI job `windows-imports` | should | S | C3 | B6.1 | no |
| B2.7 | Door animation + occupancy counter | should | S | C3 | B2.3 | no |
| B2.8 | CSF strip | should | S | SUN10 | B2.1, B1.7b | no |
| B3.1 | Incident report (`GET /api/report/{alert_id}`) + alert-card button | should | M | SUN10 | B1.5, B2.4 | no |
| B2.14 | Click a red row opens its alert card + report link | should | S | SUN10 | B2.13, B2.4, B3.1 | no |
| B2.11 | Links to `sensing.html` and the incident report | should | S | SUN10 | B2.5 | no |
| B4.3 | `start_soc.ps1` | should | S | SUN10 | B4.2 | yes (Windows run) |
| B2.10 | Sound on critical alerts | stretch | S | SUN10 | B2.5 | no |
| B1.8b | Hash-chained audit log + `GET /api/audit/verify` + dashboard indicator | stretch | M | SUN10 | B1.8, B2.5 | no |
| B6.10 | Firmware build workflow (`firmware.yml`) | stretch | M | SUN10 | B6.1 | no |
| B6.11 | Replay regression (`tools/ci/replay_regression.py`) | stretch | M | SUN10 | B6.1, A's replay | no |
| B6.12 | Headless dashboard smoke test (Playwright) | stretch | M | SUN10 | B6.5, B2.9 | no |

**C1 path = the first nine rows (B0.1 ... B1.6).** Merge them in that order; tell the team in the group chat after B1.7a (everyone can then POST events) and after B1.6 (C can connect the agent).

---

## B0.1 · Repo tree, requirements, `.env.example`, `.gitignore`, `pytest.ini`, config stubs
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** none · **Blocks:** everything (A2.1, A0.5, C and D scaffolding, B1.2)
**Covers (old IDs):** B0.1, B0.2, B0.3
**Read first:** contract §7 (tree, `.gitignore`), §8, §15 (`.env`, `hosts.yaml`, `rules.yaml`); role B §B-0; R3, R4

### Goal
The empty but complete repository skeleton exists on `main`, with `.env` ignored from the very first commit (R4), so all four people can clone and start. Importable Python packages, root `pytest.ini`, requirements, `.env.example`, config stubs.

### Files
- Create (folders get a `.gitkeep` if they would otherwise be empty): `firmware/main/`, `firmware/components/bvl_io/`, `firmware/components/bvl_csi/`, `firmware/components/bvl_badge/`, `firmware/components/bvl_radiowatch/`, `backend/bvl/core/`, `backend/bvl/ingest/`, `backend/bvl/sensing/`, `backend/bvl/rules/`, `backend/tests/`, `dashboard/js/`, `dashboard/tests/`, `agent/modules/`, `agent/tests/`, `portal/templates/`, `portal/tests/`, `radio/`, `tools/attack/`, `tools/eval/`, `tools/ci/`, `tools/tests/`, `config/` (no `recordings/` folder in git: it is gitignored, contract §7)
- Create: `backend/__init__.py` is NOT created (`backend/` is a path root). Create `backend/bvl/__init__.py`, `backend/bvl/core/__init__.py`, `backend/bvl/ingest/__init__.py`, `backend/bvl/sensing/__init__.py` (all empty), and `backend/bvl/rules/__init__.py` containing exactly `RULES = []` plus a comment `# B4.1 fills this with guarded imports`.
- Create: `backend/requirements.txt`, `.env.example`, `.gitignore`, `pytest.ini`, `backend/tests/conftest.py`, `config/hosts.yaml`, `config/rules.yaml`, `README.md` (minimal: title, one-paragraph description from contract §1, "Run" section with the commands from this file's Conventions, "Tests: `pytest`")
- Do NOT create: `config/room.yaml` (A0.5), `config/badges.yaml` (D), `config/portal_users.yaml`, `config/allowlist.yaml` (C), `config/radio.yaml` (D). Do not edit `docs/`.

### Interface (exact)
`.gitignore` (one entry per line; the file may already exist with the `recordings/` line and its comment: keep them and add the rest): `.venv/`, `data/`, `.env`, `recordings/`, `firmware/build/`, `__pycache__/`, `*.pyc`, `firmware/sdkconfig.old`, `.pytest_cache/`, `.ruff_cache/`, `node_modules/`.

`.env.example` (exact):
```
BVL_TOKEN=REPLACE_WITH_32_HEX_CHARS
BVL_SALT=REPLACE_WITH_32_HEX_CHARS
```
README must say how to generate each value (Windows `py -c "import secrets;print(secrets.token_hex(16))"`, Linux `python3 -c "import secrets;print(secrets.token_hex(16))"`) and "copy `.env.example` to `.env`; never commit `.env`".

`backend/requirements.txt` (one per line, unpinned until B6.8): `fastapi`, `uvicorn[standard]`, `pyserial`, `numpy`, `pyyaml`, `httpx`, `python-dotenv`, `jinja2`, `pytest`. Others append their own lines below a comment `# --- added by <role> ---`.

`pytest.ini` (exact):
```
[pytest]
testpaths = backend/tests agent/tests portal/tests tools/tests
pythonpath = backend tools .
```
`config/hosts.yaml` = the contract §15 example verbatim (`soc_ip`, `hosts.DESK-01 {ip, zone: desk, users: [ana]}`, `hosts.ATTACKER {ip}`).
`config/rules.yaml` = the contract §15 example verbatim (seven blocks: `tamper`, `badge_vs_body`, `login_vs_body`, `exfil`, `bruteforce`, `radio`, `usb_vs_body`, with the complete key set listed there).

### Steps
1. Per docs/WORKFLOW.md: `git worktree add ../wt/B0.1 -b <issue#>-B0.1-repo-skeleton origin/main`. Create the folders and `__init__.py` files above.
2. Write `.gitignore` FIRST and run `git check-ignore .env` (must print `.env`).
3. Write `.env.example`, `requirements.txt`, `pytest.ini`, `conftest.py`, the two config files, `README.md`.
4. `py -3.12 -m venv .venv`, install `backend/requirements.txt`, run `pytest` (expect "no tests ran", exit code 5, that is fine for this card; B1.2 adds the first tests).
5. Push; open the PR. After merge tell the team to `git pull`.

### Acceptance criteria (all must pass)
- [ ] `git check-ignore .env` prints `.env`; `git ls-files | grep -c "^.env$"` prints `0`.
- [ ] `python -c "import yaml,sys; [yaml.safe_load(open(f)) for f in ('config/hosts.yaml','config/rules.yaml')]"` exits 0.
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); import bvl.core, bvl.rules; print(bvl.rules.RULES)"` prints `[]`.
- [ ] `pytest --collect-only -q` runs without a configuration error (no tests is OK).
- [ ] All folders of contract §7 exist (`git ls-files | grep -c .gitkeep` > 0 for the empty ones).

### How to test without hardware
All of the above are shell commands.

### HUMAN steps
Repo admin (any teammate): make sure the three teammates have write access to `github.com/mnaomii/polihack-v20` (see T1).

### Out of scope
CI (B6.1), the full README run guide (B4.2), the application code (B1.x).

### Gotchas
- Repo is PUBLIC (R4): never commit a real `.env`, token, salt or personal data. `.env.example` contains placeholders only.
- `pythonpath` in `pytest.ini` needs pytest >= 7 (installed from requirements).
- Do not name a folder `bvl/` at the repo root; the package is `backend/bvl/`.

### If blocked
If the repo has uncommitted `docs/` changes, leave them alone (`docs/` is already tracked or untracked by the team); only `git add` your own files.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.2 · `events.py`: `make_event`, `validate_event`, `complete_incoming`
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C1 · **Hardware:** no
**Depends on:** B0.1 · **Blocks:** B1.3, B1.4, B1.6, B1.7a, B1.5
**Covers (old IDs):** B1.2
**Read first:** contract §11.1, §11.2, §24.2; role B §B1.2

### Goal
One module that creates and validates every event, so all roles produce identical dicts.

### Files
- Create: `backend/bvl/core/events.py`, `backend/tests/test_events.py`
- Modify: none · Do NOT touch: anything else

### Interface (exact)
```python
SEVERITIES = ("info", "low", "medium", "high", "critical")
LAYERS = ("physical", "digital", "radio", "response", "system")

def infer_layer(type: str, related_layer: str | None = None) -> str: ...
def make_event(type: str, *, severity: str = "info", layer: str | None = None, source: str,
               title: str, zone: str | None = None, host: str | None = None, data: dict | None = None,
               related=(), source_ts: float | None = None, related_layer: str | None = None,
               clock=time.time) -> dict: ...
def validate_event(ev: dict) -> None: ...        # raises ValueError("<reason>")
def complete_incoming(raw: dict, clock=time.time) -> dict: ...   # for events from producers (no id/ts)
```
- `id = "e_" + secrets.token_hex(6)`; `ts = clock()`; `title` truncated to 80 chars (if longer: first 79 chars + `…`); `related` stored as a `list`; `data` defaults to `{}`; key order = contract §11.1 order.
- `infer_layer`: prefix `zone.` `door.` `badge.` `sensing.` `mmw.` → `physical`; `auth.` `net.` `usb.` → `digital`; `radio.` → `radio`; `response.` → `response`; `system.` → `system`; `alert.` → `related_layer` if given else `system`; any other prefix → `system`.
- `validate_event(ev)` raises `ValueError` with a readable message when: a required key is missing (`type, layer, severity, source, title`), `type` has no `.`, `severity` not in `SEVERITIES`, `layer` not in `LAYERS`, `title` empty; for `alert.*`: severity not in (`medium`,`high`,`critical`), or `data.explanation` / `data.response` missing or empty, or `data.csf` missing / not a non-empty list. If `data.csf` is present on ANY event: call `bvl.csf.check(ids)` (D6.2) inside `try/except ImportError` (module missing → skip + log one warning); an unknown id makes `check` raise, which you re-raise as `ValueError`.
- `complete_incoming(raw)`: copy of `raw`; require `type`, `source`, `title` (else `ValueError`); default `severity="info"`, `data={}`, `related=[]`, `zone=None`, `host=None`, `source_ts=None`; infer `layer` if missing; **always overwrite** `id` and `ts`; delete any producer-supplied `data.body_check` (producers never set it, §11.1); call `validate_event`; return the event.

### Steps
1. Write the three functions exactly as above.
2. Tests (`test_events.py`, use `clock=lambda: 1000.0`): id format regex `^e_[0-9a-f]{12}$`; each prefix of `infer_layer`; `alert.` with and without `related_layer`; title truncation to 80; `validate_event` rejects: unknown severity, `alert.tailgate` without `data.explanation`, `alert.tailgate` with severity `info`, `data.csf=["NOPE"]` when `bvl.csf` exists (skip this test with `pytest.importorskip("bvl.csf")`); `complete_incoming` overwrites a supplied `id`/`ts` and strips `body_check`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_events.py -q` → all pass, including the cases listed in Steps.
- [ ] `python -c "import sys;sys.path.insert(0,'backend');from bvl.core.events import make_event;print(make_event('zone.enter',source='sensing',title='x',zone='desk')['layer'])"` prints `physical`.
- [ ] `pytest` (plain) passes.

### How to test without hardware
Pure functions; pytest only.

### Out of scope
Body-check enrichment (B1.10), the bus (B1.3).

### Gotchas
- `bvl.csf` is D's file and may not exist yet: guarded import (see Conventions).
- `ts` is the backend receive time; never trust a producer's `ts`.

### If blocked
No `bvl.csf` yet: validation of csf ids is skipped; B6.6 later checks ids in CI.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.3 · `bus.py`: non-blocking event bus
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B1.2 · **Blocks:** B1.1, B1.5, B1.8, B1.10
**Covers (old IDs):** B1.3
**Read first:** contract §11, §12.2 (`/ws/ui`), §13.2 (`ctx.recent`); role B §B1.3

### Goal
The in-process spine: every event is enriched, remembered, recorded, shown to the dashboard and handed to the rules, without ever blocking the producer.

### Files
- Create: `backend/bvl/core/bus.py`, `backend/tests/test_bus.py`
- Do NOT touch: anything else

### Interface (exact)
```python
class EventBus:
    def __init__(self, maxlen: int = 5000, clock=time.time): ...
    def add_enricher(self, fn: Callable[[dict], None]) -> None      # mutates the event in place; runs first (used by B1.10)
    def add_listener(self, fn: Callable[[dict], None]) -> None      # sync callbacks after the ring append (used by RoomState.apply_event)
    def attach_recorder(self, rec) -> None                           # rec.write(ev: dict) -> None (B1.8)
    def attach_engine_queue(self, q: asyncio.Queue) -> None         # rule engine consumes events from here
    def subscribe_ui(self) -> asyncio.Queue                          # new queue, maxsize 200, items are full /ws/ui messages (dicts)
    def unsubscribe_ui(self, q: asyncio.Queue) -> None
    def publish(self, ev: dict) -> dict                              # sync, never blocks, returns ev
    def publish_ui(self, msg: dict) -> None                          # broadcast any /ws/ui message ({"kind":"state",...})
    def get(self, event_id: str) -> dict | None
    def since(self, ts: float, limit: int = 200) -> list[dict]       # events with ev["ts"] > ts, OLDEST first, at most the newest `limit`
    def recent(self, type_prefix: str, within_s: float, now: float | None = None, **match) -> list[dict]  # oldest first
    dropped_ui: int      # counter of messages dropped for slow clients
    dropped_engine: int
```
- `publish` order: enrichers → append to ring (`collections.deque(maxlen)`) + id index → listeners → recorder → engine queue (`put_nowait`, on `QueueFull` increment `dropped_engine`) → every UI queue with `{"kind":"event","event":ev}` (`put_nowait`; on `QueueFull` increment `dropped_ui` and drop the message for that client only). An exception in one enricher/listener/recorder is caught and logged; it never stops the others.
- `recent` matching: `type_prefix` matches `ev["type"].startswith(prefix)`; `within_s` compares `ev["ts"] >= now - within_s`; keyword filters: `data__<field>=value` → `ev["data"].get(field) == value`; plain `zone=`, `host=`, `source=`, `severity=` → top-level equality.

### Steps
1. Implement. 2. Tests: ring size limit (maxlen=3, publish 5 → `since(0)` returns last 3); `since` ordering and `limit`; `recent("badge.swipe", 10, data__authorized=True)` with fake clock; enricher output visible in ring; a raising listener does not stop the recorder (use a fake recorder); a UI queue of 200 full → `dropped_ui` increments and `publish` returns immediately (use `asyncio.run` inside the test, no pytest-asyncio).

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_bus.py -q` → all pass with the cases above.
- [ ] Publishing 10 000 events takes < 1 s in the test (non-blocking).
- [ ] `pytest` passes.

### How to test without hardware
pytest only.

### Out of scope
Recorder implementation (B1.8), body-check function (B1.10), engine consuming the queue (B1.5).

### Gotchas
- `publish` is called from the event loop thread AND from rule threads (B1.5 auth check runs in a thread): guard the ring and id index with a `threading.Lock`; call `put_nowait` via `loop.call_soon_threadsafe` only if `self.loop` is set (attribute `loop: asyncio.AbstractEventLoop | None = None`, set by B1.1) and the caller is not on that loop; otherwise call directly.
- Never `await` inside `publish`.

### If blocked
Skip the thread-safety wrapper first (single-thread) and add it before B1.5 is merged.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.4 · `state.py`: `RoomState` (with `extras`, `body_in`, sim zones)
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B1.2 · **Blocks:** B1.1, B1.5, B1.10, B2.3
**Covers (old IDs):** B1.4
**Read first:** contract §14, §15 (`hosts.yaml`), R5; role B §B1.4; role A §A-3.6 (`state_fragment`)

### Goal
The single object holding everything of contract §14, usable by rules (`st.body_in("desk")`) with or without hardware (sim mode derives zones from injected events).

### Files
- Create: `backend/bvl/core/state.py`, `backend/tests/test_state.py`
- Do NOT touch: anything else

### Interface (exact)
```python
class RoomState:
    mode: str = "live"                 # "live" | "replay" | "sim"
    armed: bool = False
    extras: dict                       # R5: other roles stash objects here, e.g. st.extras.setdefault("badge_ledger", BadgeLedger()). NOT serialised.
    def __init__(self, room_cfg: dict, hosts_cfg: dict, clock=time.time): ...
    def set_sensing_fragment(self, frag: dict) -> None   # from sensing.state_fragment(): keys zones, links, nodes, occupancy, sensing, calibration
    def apply_event(self, ev: dict) -> None              # registered with bus.add_listener (B1.1)
    def body_in(self, zone: str | None) -> bool          # occupied OR presumed; False if zone is None/unknown
    def zone_empty(self, zone: str | None) -> bool       # not body_in
    def zone_for(self, host: str | None = None, user: str | None = None) -> str | None   # via hosts_cfg["hosts"]
    def set_agent(self, host: str, **fields) -> None     # connected/locked/isolated/suspended_pids
    def set_mode(self, mode: str) -> None
    def reset_sim(self) -> None                          # clears sim zones, occupancy, sim sensing -> "ok"
    def snapshot(self) -> dict                           # JSON-serialisable, exactly contract §14 keys
```
`snapshot()` keys: `ts` (clock), `mode`, `armed`, `sensing`, `occupancy`, `zones`, `links`, `nodes`, `agents`, `calibration`, `radio`, `last_badge`. A zone is `{"occupied": bool, "presumed": bool, "last_motion": float|None, "score": float}`. Zone ids come from `room_cfg["zones"]` keys, default `["door","desk","workbench","rack"]` when `room_cfg` is empty.

`apply_event(ev)` rules:
- Always: `system.armed` → `armed = data.armed`; `system.mode` → `mode = data.mode`; `badge.swipe` → `last_badge = {"ts": ev.ts, "holder": data.holder, "authorized": data.authorized}`; `auth.lock` (host) → agent `locked=True`; `auth.unlock` (host) → `locked=False`; `system.agent` → agent `connected`; `radio.rogue_ap` / `radio.deauth_burst` do not change `radio` (scanner summary comes via the fragment; `radio` default `{"aps": []}`).
- **Only when `mode == "sim"`**: `zone.enter` → zone `occupied=True`, `presumed=False`, `last_motion=ev.ts`, `score=data.confidence or 1.0`; `zone.exit` → `occupied=False`, `presumed=False`, `score=0.0`; `door.cross` → `occupancy = data.occupancy_after` if present else `max(0, occupancy ± 1)` for `direction` `in`/`out`; `alert.sensing_blinded` → sim sensing `"blinded"`; `sensing.calibrated` → sim sensing `"ok"`.
- **Blinded flag (contract §14):** in every mode, if `extras.get("blinded")` is true, `snapshot()["sensing"]` is `"blinded"` (A's tamper rule sets and clears the flag). Otherwise:
- In sim mode `snapshot()["sensing"]` = sim sensing (default `"ok"`), `links` = `{}`, `nodes` = `{}`, `calibration` = `{"empty_at": None, "zones": []}`. In live/replay mode zones/links/nodes/occupancy/sensing/calibration come from the last fragment (each `nodes[n]` includes `channel`, contract §14); with no fragment yet: all zones empty, `sensing="uncalibrated"`, occupancy 0.
- `agents` default `{}`; each host entry default `{"connected": False, "locked": False, "isolated": False, "suspended_pids": []}`.
- `zone_for(host, user)`: `hosts_cfg["hosts"][host]["zone"]` if host given and bound; else first host whose `users` list contains `user` and has a `zone`; else `None`.

### Steps
1. Implement. 2. Tests: sim zone enter/exit and `body_in`; `presumed=True` via fragment counts as body; `door.cross` in/out floor at 0; `zone_for("DESK-01")=="desk"`, `zone_for(user="ana")=="desk"`, `zone_for("ATTACKER") is None`; `extras` persists and is absent from `snapshot()`; `extras["blinded"] = True` → `snapshot()["sensing"] == "blinded"` (live with an `ok` fragment, and sim), back to the fragment value when `False`; `json.dumps(snapshot())` works; `reset_sim`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_state.py -q` → all pass with the cases above.
- [ ] `pytest` passes.

### How to test without hardware
Feed `apply_event(make_event("zone.enter", source="sensing", title="t", zone="desk"))` after `set_mode("sim")`.

### Out of scope
Registering the listener, the 5 Hz broadcast (B1.1), body-check (B1.10).

### Gotchas
- `extras` holds non-JSON objects (R5): never put it in `snapshot()`.
- Sim-mode zone logic must not run in live mode: A's `SensingEngine` owns zones there.
- Rules treat `occupied OR presumed` as a body.

### If blocked
No `room.yaml` yet (A0.5): use the default zone ids above.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.1 · `app.py` + `Runtime` + config loading + background tasks
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B1.3, B1.4 · **Blocks:** B1.7a, B1.6, B1.5, B1.8
**Covers (old IDs):** B1.1
**Read first:** contract §5, §8 (run command), §15; role B §B1.1

### Goal
`uvicorn app:app` starts a FastAPI process wiring bus + state + background tasks, with guarded optional parts (engine, hub, recorder, sensing, ingest) that later cards fill in.

### Files
- Create: `backend/app.py`, `backend/bvl/core/config.py`, `backend/bvl/core/runtime.py`, `backend/bvl/core/ingest_glue.py`, `backend/tests/test_app_boot.py`
- Do NOT touch: other roles' folders

### Interface (exact)
`config.py`:
```python
def repo_root() -> Path            # env BVL_ROOT if set, else Path(__file__).resolve().parents[3]
def load_env(root: Path | None = None) -> dict   # python-dotenv load of <root>/.env into os.environ (does not override already-set vars); returns {"BVL_TOKEN":..., "BVL_SALT":...} from os.environ
def load_yaml(name: str, root: Path | None = None) -> dict   # reads <root>/config/<name>.yaml; {} if missing
```
`runtime.py`:
```python
@dataclass
class Runtime:
    root: Path; token: str; salt: str
    room_cfg: dict; hosts_cfg: dict; rules_cfg: dict
    bus: EventBus; state: RoomState
    clock: Callable[[], float] = time.time
    engine: "RuleEngine | None" = None      # B1.5
    hub: "AgentHub | None" = None           # B1.6
    recorder: "Recorder | None" = None      # B1.8
    sensing: object | None = None           # A's SensingEngine or None
    ingest: "IngestGlue | None" = None
    loop: asyncio.AbstractEventLoop | None = None
    def emit(self, ev: dict) -> dict:       # complete_incoming(ev, clock) then bus.publish; used as `emit` by sensing, record hooks (R1), sim
```
`ingest_glue.py`: `class IngestGlue` with `__init__(self, rt)`, `feed_line(self, line: str, recv_ts: float | None = None, origin: str = "live") -> bool` (delegates to A's `bvl.ingest.pipeline.IngestPipeline.feed_line(line, recv_ts, origin)`; if A's module is missing: log one warning, return `False`), `async set_mode(self, mode: str, file: str | None = None) -> None` (no-op that logs when A's pipeline is missing), `start(self, loop) -> None`, `stop(self) -> None`, `broadcast_command(self, line: str) -> bool` (forwards to A's serial source, `False` + warning if missing), `record(self, action: str, scenario: str | None = None) -> str | None` (forwards to A's raw recorder, A6.1; raises `NotImplementedError` if missing, which the route turns into 503).
`app.py`:
```python
def create_app(root: Path | None = None, start_background: bool = True) -> FastAPI: ...
app = create_app()        # module level, so `uvicorn app:app --app-dir backend` works
```
- `create_app`: `load_env`; if `BVL_TOKEN` missing or empty → `RuntimeError("BVL_TOKEN not set: copy .env.example to .env and fill it")`; load `hosts`, `rules`, `room` yaml; build `EventBus`, `RoomState(room_cfg, hosts_cfg)`, `Runtime`; `bus.add_listener(state.apply_event)`; store as `app.state.rt`. Try to build A's `SensingEngine(room_cfg, rt.emit)` from `bvl.sensing.engine` (guarded; else `None`). Routers are added by B1.7a/b/c, hub by B1.6, engine by B1.5.
- Startup event: set `rt.loop = asyncio.get_running_loop()`, `bus.loop = rt.loop`; if `start_background`, create tasks: `engine_tick` every 0.2 s (calls `rt.engine.tick(now)` if engine exists), `sensing_tick` every 0.1 s (`rt.sensing.tick(clock())` if sensing exists, wrapped in try/except), `state_broadcast` every 0.2 s (5 Hz): if `rt.sensing` exists call `rt.state.set_sensing_fragment(rt.sensing.state_fragment())` then `bus.publish_ui({"kind":"state","state": rt.state.snapshot()})`, `recorder_flush` every 1 s (`rt.recorder.flush()` if exists). Each task loop catches and logs exceptions and continues.
- Serving the dashboard is B1.7a.

### Steps
1. Implement the four modules and `app.py`. 2. `test_app_boot.py`: with `tmp_path` as root containing `.env` (`BVL_TOKEN=t`) and `config/hosts.yaml`, `create_app(root=tmp_path, start_background=False)` returns an app with `app.state.rt.token == "t"`; missing token → `RuntimeError`; `load_yaml("room")` returns `{}` when missing. (Clear `BVL_TOKEN` from `os.environ` with `monkeypatch.delenv` in the missing-token test.)

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_app_boot.py -q` → all pass.
- [ ] With a real `.env`: start the backend with the run command from Conventions; log shows `Uvicorn running on ...:8000`; process stays up for 10 s without tracebacks (without A's code present).
- [ ] `pytest` passes.

### How to test without hardware
Everything here is hardware-free.

### Out of scope
Routes (B1.7a-c), engine (B1.5), hub (B1.6), recorder (B1.8).

### Gotchas
- `app = create_app()` at import raises when `.env` is missing; tests set `BVL_TOKEN` via `conftest.py` (B0.1) before importing `app`.
- The module-level `app` needs the token only at import time; keep everything else lazy.
- A's `SensingEngine` signature: `SensingEngine(room_cfg: dict, emit: Callable[[dict], None])` (role A §A-3.6, confirmed in T2).

### If blocked
A's modules absent: leave `rt.sensing = None`; the backend runs in sim-style state.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.7a · API part a: events, state, `/ws/ui`, token check, dashboard serving
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B1.1 · **Blocks:** B1.9a, B2.1, B1.6, B1.7b
**Covers (old IDs):** B1.7 (part a: routes needed for C1)
**Read first:** contract §11.1, §12.1, §12.2, §17; role B §B1.7

### Goal
Everyone can `POST /api/events`, read state/events, and the dashboard can open `/ws/ui`. This unblocks A, C, D.

### Files
- Create: `backend/bvl/core/api.py`, `backend/bvl/core/security.py`, `backend/tests/test_api_a.py`, `dashboard/index.html` (placeholder only if B2.1 is not merged: `<!doctype html><title>BVL</title><!--BVL_TOKEN_SCRIPT-->`)
- Modify: `backend/app.py` (include router, mount static LAST)
- Do NOT touch: dashboard JS/CSS (B2.1)

### Interface (exact)
`security.py`: `def token_ok(supplied: str | None, expected: str) -> bool` (uses `secrets.compare_digest`; `None`/empty → False); `def report_auth_failure(rt, where: str, client: str) -> None` publishes `system.auth_failure` (`layer system`, `severity medium`, `source "engine"`, `title "Bad token on <where>"`, `data {"where": where, "client": client}`), at most once per 5 s per `(where, client)`.
`api.py`: `def build_router(rt) -> APIRouter` and dependency `require_token` (reads `Authorization: Bearer <tok>`; bad/missing → HTTP 401 `{"detail":"unauthorized"}` + `report_auth_failure`).

Routes in this card:
| Route | Auth | Behaviour |
|---|---|---|
| `GET /api/health` | no | `{"ok": true, "mode": rt.state.mode}` (contract §12.1; B6.5 adds `rules_loaded`) |
| `POST /api/events` | token | body = event without `id`/`ts` → `complete_incoming` → `bus.publish` → `{"id": "e_..."}`; invalid → 422 `{"detail": "<ValueError text>"}` |
| `GET /api/events?since=<ts>&limit=200` | no | `bus.since(since, limit)` (since default 0, limit default 200, max 1000) → JSON list, oldest first |
| `GET /api/state` | no | `rt.state.snapshot()` |
| `WS /ws/ui` | no | on connect send `{"kind":"hello","mode":<mode>,"server_time":<clock()>}` then `{"kind":"state","state":<snapshot>}`; then forward the queue from `bus.subscribe_ui()`; unsubscribe in `finally` |
| `GET /` and `GET /index.html` | no | read `dashboard/index.html`, replace the marker `<!--BVL_TOKEN_SCRIPT-->` with `<script>window.BVL_TOKEN="<token>";</script>` (demo-grade, see contract §12/§17), `text/html` |
| static | no | `app.mount("/", StaticFiles(directory=<root>/dashboard))` added **after** all API/WS routes |

Exact curl:
```
curl -s -X POST $BASE/api/events -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" \
  -d '{"type":"zone.enter","source":"sensing","title":"Movement in Desk zone","zone":"desk","data":{"confidence":0.82}}'
# -> {"id":"e_3f9a1c2b7d10"}
curl -s "$BASE/api/events?since=0&limit=5"      # -> [ {...event with id, ts, layer "physical"...} ]
curl -s -o /dev/null -w "%{http_code}\n" -X POST $BASE/api/events -H "Content-Type: application/json" -d '{}'   # -> 401
```
`/ws/ui` messages (contract §12.2): `{"kind":"event","event":{...}}`, `{"kind":"state","state":{...}}`, `{"kind":"hello","mode":"live","server_time":1765011234.5}`.

### Steps
1. Write `security.py`, `api.py`. 2. Include the router in `create_app`; add the `/` route, then the static mount last. 3. Tests with `fastapi.testclient.TestClient(create_app(root=tmp_path, start_background=False))` (tmp root with `.env` and a `dashboard/index.html` containing the marker): POST without token → 401 and a `system.auth_failure` event appears; POST with token → id, then `GET /api/events` lists it with `layer == "physical"`; `GET /` contains `window.BVL_TOKEN="t"`; `with client.websocket_connect("/ws/ui") as ws:` first message `kind == "hello"`, second `kind == "state"`, then POST an event and receive `kind == "event"`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_api_a.py -q` → all pass with the cases above.
- [ ] The three curl commands above give the stated output against a running backend.
- [ ] `pytest` passes.

### How to test without hardware
TestClient + curl.

### Out of scope
Control endpoints, `/api/auth/check`, ingest, config (B1.7b); mode (B1.7c); agent socket (B1.6).

### Gotchas
- Register the static mount last or it shadows `/api/*`.
- Do not log the token. The injected token is demo-grade; the README (B4.2) says TLS + real auth for production.
- A slow `/ws/ui` client must not stall the bus: the bus already drops messages for it (B1.3).

### If blocked
Dashboard not ready: the placeholder `index.html` is enough for C1.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.9a · `tools/inject.py` (single events)
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C1 · **Hardware:** no
**Depends on:** B1.7a · **Blocks:** B2.1 (acceptance), B1.9b, everybody's sim testing
**Covers (old IDs):** B1.9 (part a: the CLI for single events)
**Read first:** role B §B1.9; contract §11.2, §15 (`.env`)

### Goal
One command pushes any event into the backend, so C and D can develop without hardware.

### Files
- Create: `tools/inject.py`, `tools/tests/test_inject.py`
- Do NOT touch: backend

### Interface (exact)
```
py tools\inject.py <type> [--zone Z] [--host H] [--data JSON] [--severity S] [--title T] [--source SRC] [--layer L] [--related ID[,ID...]] [--url http://localhost:8000] [--dry-run]
py tools\inject.py --scenario NAME [--wait]        # added by B1.9b
py tools\inject.py --list-scenarios                 # added by B1.9b
```
- `build_event(args) -> dict` (importable; the test calls it) and `main(argv: list[str] | None = None) -> int`.
- Defaults: `severity="info"`; `title = f"{type}" + (f" {zone}" if zone) + (f" {host}" if host)`; `source`: `zone.* door.* sensing.*` → `sensing`; `badge.*` → `badge`; `auth.attempt|auth.login|auth.api_call` → `portal`; other `auth.* net.* usb.*` → `agent:<host>` if `--host` else `portal`; `radio.*` → `radio`; everything else → `operator`. `--data` is a JSON object string (default `{}`); `--related` splits on commas.
- Token: env `BVL_TOKEN`, else `.env` at the repo root (parse `BVL_TOKEN=` line); none → print `BVL_TOKEN not found: set it or create .env` and return 2.
- POST `<url>/api/events` with `Authorization: Bearer <token>` using `httpx`; success prints the returned id (`e_...`) and returns 0; HTTP error prints status + body and returns 1. `--dry-run` prints the JSON payload and returns 0 without any network or token.

Examples (must work exactly; from role B §B1.9):
```
py tools\inject.py zone.enter --zone desk
py tools\inject.py door.cross --data "{\"direction\":\"in\"}"
py tools\inject.py badge.swipe --data "{\"holder\":\"Ana\",\"authorized\":true,\"uid_hash\":\"x\"}"
py tools\inject.py usb.inserted --host DESK-01 --data "{\"drive\":\"E:\",\"kind\":\"storage\",\"volume_label\":\"KINGSTON\",\"volume_serial_hash\":\"x\"}"
```

### Steps
1. Implement with `argparse` (the `type` positional is optional when `--scenario`/`--list-scenarios` is used; those two flags only print "not available until B1.9b" in this card). 2. Tests: `build_event` default source for each prefix above; `--data` merge; `main(["zone.enter","--zone","desk","--dry-run"])` returns 0 and prints JSON containing `"zone": "desk"`; missing token returns 2 (use `monkeypatch.delenv` and a `tmp_path` cwd with no `.env`; the `.env` lookup path is a module constant `ENV_PATH` the test patches).

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_inject.py -q` → all pass.
- [ ] With the backend running: `py tools\inject.py zone.enter --zone desk` prints `e_<12 hex>`; `curl -s "$BASE/api/events?since=0&limit=1"` shows that event with `"type":"zone.enter","zone":"desk","layer":"physical"`.
- [ ] `py tools\inject.py door.cross --data "{\"direction\":\"in\"}" --dry-run` prints JSON with `"source": "sensing"`.

### How to test without hardware
Backend running + the commands above.

### Out of scope
Scenarios (B1.9b), dashboard dev panel (B2.9).

### Gotchas
- On Windows quoting, JSON needs the `\"` form shown above. Accept also single-quoted JSON on Linux.
- Use `py` on Windows, `python`/`python3` elsewhere.

### If blocked
Backend not merged yet: use `--dry-run`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.1 · Dashboard skeleton, WebSocket client, timeline
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B1.7a, B1.9a · **Blocks:** every B2.x card, B6.3
**Covers (old IDs):** B2.1, B2.2
**Read first:** contract §11.1, §12.2; role B §B-2 (layout, B2.1, B2.2, audience note); Conventions (dashboard rules)

### Goal
Opening `http://localhost:8000/` shows a live timeline of injected events and a button that locks DESK-01. The page skeleton contains every DOM container later cards fill (so later cards never fight over `index.html`).

### Files
- Create: `dashboard/index.html`, `dashboard/app.js`, `dashboard/style.css`, `dashboard/package.json`, `dashboard/js/store.js`, `dashboard/js/api.js`, `dashboard/js/ws.js`, `dashboard/js/timeline.js`, `dashboard/js/logic.js`, `dashboard/tests/logic.test.mjs`
- Do NOT touch: `dashboard/sensing.html`, `dashboard/sensing.js` (A)

### Interface (exact)
`dashboard/package.json`: `{"type":"module"}`.
`index.html`: `<head>` contains the marker `<!--BVL_TOKEN_SCRIPT-->`, `<link rel="stylesheet" href="style.css">`, `<script type="module" src="app.js"></script>`. Body = layout of role B §B-2 with these **DOM ids (new names; later cards rely on them)**:
- top bar `#topbar` containing `#mode-badge`, `#nodes-status`, `#agent-status`, `#armed-toggle`, `#sensing-status`, `#conn-status`, `#audit-status`, `#link-sensing`, `#link-preflight`, `#link-report`
- `#csf-strip` with six tiles `#csf-GV #csf-ID #csf-PR #csf-DE #csf-RS #csf-RC` (static text GV ID PR DE RS RC)
- left panel `#map-panel` containing `<svg id="floor-map">` and `#occupancy`
- right column: `#alert-card` (text "No active alert" in `#alert-title`), tab buttons `#tab-timeline`, `#tab-logsvsbody`, panels `#panel-timeline` (contains `#timeline-filters` and `<ul id="timeline">`) and `#panel-logsvsbody` (hidden, contains `#lvb-filters` and `<table id="lvb-table"><tbody id="lvb-body">`)
- bottom `#controls` with only `#btn-lock-desk01` (label "Lock DESK-01") for now; `#toast` div for messages.
`js/store.js` exports: `store = {events: [], byId: new Map(), state: null, mode: "live", connected: false, token: window.BVL_TOKEN}`, `pushEvent(ev)` (dedup by `id`, keep max 2000, then call listeners), `setState(st)`, `setHello(msg)`, `onEvent(fn)`, `onState(fn)`, `onHello(fn)`, `onConnection(fn)`.
`js/api.js` exports `api(path, {method="GET", body}={})` → fetch with header `Authorization: Bearer ${store.token}` and JSON body; throws `Error(text)` on non-2xx; returns parsed JSON.
`js/ws.js` exports `connectWs()`: opens `ws(s)://<host>/ws/ui`, handles `kind` `hello|state|event` into the store, sets `store.connected`, reconnects with delay 1 s doubling up to 5 s. On (re)connect it first calls `api("/api/events?since=0&limit=200")` and pushes each event.
`js/logic.js` (pure, no DOM; exports used by node tests): `layerOf(ev)` (returns `ev.layer`), `severityRank(sev)` (`info 0, low 1, medium 2, high 3, critical 4`), `hhmmss(ts)` (local time `HH:MM:SS`), `LAYER_ICON = {physical:"🚶", digital:"💻", radio:"📡", response:"🛡", system:"⚙"}`, `SEV_WORD = {info:"INFO", low:"LOW", medium:"MED", high:"HIGH", critical:"CRIT"}`.
`js/timeline.js` exports `initTimeline()`: for every event (newest on top, max 500 rows) creates `<li class="tl-row layer-<layer> sev-<severity>" data-event-id="<id>" data-type="<type>">` with children `.tl-time` (hhmmss), `.tl-icon`, `.tl-layer` (layer name), `.tl-title`, `.tl-sev` (word from `SEV_WORD`; alerts also show "⚠"). Click toggles a `<pre class="tl-json">` with `JSON.stringify(ev.data, null, 2)`. For `alert.*`, add `<ul class="tl-children">` with one `li.tl-row.tl-child[data-event-id=<related id>]` per `related` id found in `store.byId` (title + time), indented 24 px. Filter chips `.chip-filter[data-layer="physical|digital|radio|response"]` (inside `#timeline-filters`) toggle a CSS class `hidden-layer-<layer>` on `#timeline`. 
`app.js`: imports all modules, `connectWs()`, `initTimeline()`, wires `#btn-lock-desk01` click → `api("/api/control/lock",{method:"POST",body:{host:"DESK-01"}})` and shows the result (`cmd_id` or the error) in `#toast` for 4 s.

### Steps
1. Create files above; `style.css` uses the palette in Conventions, `font-size:18px`, CSS grid for the role B layout (1920x1080 target, the page may scroll below that).
2. `logic.test.mjs` uses `node:test`: tests `severityRank`, `hhmmss(0)` format `HH:MM:SS`, `LAYER_ICON` has the five layers.
3. Manual check with the backend running.

### Acceptance criteria (all must pass)
- [ ] `node --check dashboard/app.js dashboard/js/*.js` exits 0 (each file; `node --check` takes one file at a time: loop). `node --test dashboard/tests` → all pass.
- [ ] No `http://` or `https://` string in `index.html` `src`/`href` attributes.
- [ ] Inject → show: `py tools\inject.py zone.enter --zone desk` → within 1 s a new first child of `#timeline` exists with `data-type="zone.enter"`, classes `layer-physical sev-info`, `.tl-title` = `zone.enter desk`.
- [ ] Reload the page: the previously injected events are still listed (filled from `/api/events`).
- [ ] Stop and restart the backend: `#conn-status` shows "offline" then returns to "online" without reloading the page (and `store.connected` toggles).
- [ ] Click `#btn-lock-desk01` with no agent connected: `#toast` shows a `cmd_id` (after B1.6; before B1.6 it shows the HTTP error, acceptable).

### How to test without hardware
Backend + `tools/inject.py` as above.

### Out of scope
Map (B2.3), alert card (B2.4), top-bar content (B2.5), controls (B2.6), Logs vs Body (B2.12). Leave their containers empty.

### Gotchas
- 18 px minimum body text; projector readability is a requirement.
- Never use external fonts/CDNs (venue Wi-Fi may be down; B6.3 fails the build on them).
- `window.BVL_TOKEN` is injected by the backend only when the page is served from `/`; opening the file directly has no token.

### If blocked
WebSocket problems → poll `/api/events?since=<last ts>` every 500 ms (role B "When you are blocked"): implement as a fallback in `ws.js` after 3 failed reconnects.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.6 · `agents.py`: `/ws/agent`, command channel, lock/release endpoints
**Role:** B (Platform) · **Priority:** must · **Size:** L · **Milestone:** C1 · **Hardware:** no (live check needs C's agent)
**Depends on:** B1.1, B1.7a · **Blocks:** B1.5, B5.1, C's agent integration
**Covers (old IDs):** B1.6
**Read first:** contract §12.2 (agent protocol), §17, §24.2 (response ids); role B §B1.6

### Goal
C's desk agent can connect, authenticate, send events, receive `lock`/`isolate`/`release`/`suspend`/`resume` commands and return results; the dashboard (and curl) can lock DESK-01.

### Files
- Create: `backend/bvl/core/agents.py`, `backend/tests/test_agents.py`
- Modify: `backend/bvl/core/api.py` (add the two routes + `/ws/agent` route), `backend/app.py` (build `rt.hub`)
- Do NOT touch: C's `agent/`

### Interface (exact)
```python
class AgentHub:
    def __init__(self, rt, cmd_timeout_s: float = 5.0): ...
    async def handle_ws(self, ws: WebSocket) -> None
    def send_command(self, host: str, cmd: str, args: dict | None = None, reason: str = "") -> str   # sync, thread-safe, returns cmd_id "c_" + 4 hex
    def connected_hosts(self) -> list[str]
```
Protocol (contract §12.2, exact):
- Client first message `{"kind":"hello","host":"DESK-01","token":"<BVL_TOKEN>","agent_version":"0.2.0","capabilities":[...]}`. Bad/missing token (compare with `security.token_ok`) → `report_auth_failure(rt,"ws/agent",<client ip>)` then `await ws.close(code=4401)`. Good → send `{"kind":"welcome"}`, set `state.set_agent(host, connected=True)`, store capabilities, publish `system.agent {host, connected: true}` (layer system, severity info, source `engine`). A second connection for the same host replaces the first (close the old one with code 1000).
- Agent → server: `{"kind":"event","event":{...}}` → `complete_incoming`, then force `source = "agent:<host>"` and `host = <host>`, publish; invalid events are logged and dropped. An agent-sent `response.release` with `data.by == "failsafe"` (the agent's 10-minute auto-release, contract §11.2/§17, C1.7) also sets `state.set_agent(host, isolated=False, suspended_pids=[])`. `{"kind":"ping"}` → reply `{"kind":"pong"}`. `{"kind":"cmd_result","cmd_id","ok","detail"}` → resolve pending.
- Server → agent: `{"kind":"cmd","cmd_id":"c_ab12","cmd":"lock","args":{...}}`.
- `send_command`: if host not connected → publish `response.failed {cmd, host, error:"agent not connected"}` (severity medium) and still return the cmd_id. Else send the cmd message (thread-safe via `rt.loop.call_soon_threadsafe`), register pending, and schedule a timeout after `cmd_timeout_s` (5 s): still pending → publish `response.failed {cmd, host, error:"no cmd_result within 5 s"}`.
- On `cmd_result` publish a `response.*` event (source `engine`, host set, `related` = [] , `data.cmd_id`, `data.detail`, `data.ok`, `data.csf`):
  | cmd | event type | extra data | `data.csf` | state update when ok |
  |---|---|---|---|---|
  | `lock` | `response.lock` | `{host, ok, detail, cmd_id}` | `["RS.MI-01"]` | `locked=True` |
  | `isolate` | `response.isolate` | same | `["RS.MI-01"]` | `isolated=True` |
  | `release` | `response.release` | `{host, ok, detail, cmd_id, by}` (`by = args.get("by","rule")`; values `operator` / `rule`; `failsafe` only ever comes from the agent itself) | `["RC.RP"]` | `locked=False, isolated=False` |
  | `suspend` | `response.suspend` | `{host, pid, process, ok, detail}` from the command args | `["RS.MI-01"]` | add pid to `suspended_pids` |
  | `resume` | `response.release` + `data.cmd="resume"` | `{host, ok, detail, cmd_id, by, cmd}` | `["RC.RP"]` | remove pid |
  | other (e.g. `usb_block`) | `response.lock` + `data.cmd=<cmd>` | as lock | `["RS.MI-01"]` | none |
  | `usb_unblock` | `response.release` + `data.cmd` | as release | `["RC.RP"]` | none |
  Severity: `info` when `ok`, `medium` when not ok. Titles: `"Locked DESK-01"`, `"Isolated DESK-01"`, `"Released DESK-01"`, `"Suspended <process> on DESK-01"`; a failed one: `"<Cmd> failed on DESK-01"`.
- Disconnect → `state.set_agent(host, connected=False)` + `system.agent {host, connected:false}`.

Routes added to `api.py`:
```
curl -s -X POST $BASE/api/control/lock    -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"host":"DESK-01"}'   # -> {"cmd_id":"c_ab12"}
curl -s -X POST $BASE/api/control/release -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"host":"DESK-01"}'   # -> {"cmd_id":"c_cd34"}
```
`release` sends `args={"by":"operator"}`. Both need the token; `host` required (422 otherwise). `WS /ws/agent` route calls `rt.hub.handle_ws`.

### Steps
1. Implement the hub; 2. routes; 3. tests with `TestClient.websocket_connect("/ws/agent")`: bad token → closes with code 4401 and a `system.auth_failure` event; good hello → `welcome` and `state.agents["DESK-01"]["connected"] is True`; `POST /api/control/lock` → the websocket receives `{"kind":"cmd","cmd":"lock",...}`; reply `cmd_result ok:true` → `response.lock` event appears with `data.csf == ["RS.MI-01"]` and `state.agents["DESK-01"]["locked"] is True`; no reply → with `cmd_timeout_s=0.2` a `response.failed` appears; lock with no agent connected → immediate `response.failed`; agent `event` message of `auth.unlock` → published with `source == "agent:DESK-01"`; agent `event` `response.release {by:"failsafe", cmd_id:null}` after an isolate → `state.agents["DESK-01"]["isolated"] is False`; a `ping` gets `pong`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_agents.py -q` → all pass with the cases above.
- [ ] `pytest` passes.

### How to test without hardware
Tests above, or a 15-line fake agent with the `websockets` library: connect to `ws://localhost:8000/ws/agent`, send hello, print what arrives while you run the lock curl.

### HUMAN steps
At C1, with C's real agent on DESK-01 (elevated): click `#btn-lock-desk01` on the dashboard; the DESK-01 screen locks and the timeline shows `response.lock`. Record the result in `docs/integration-log.md` (B4.4).

### Out of scope
Rule-triggered commands (`ctx.command` in B1.5 calls `hub.send_command`), preflight test lock (B5.1).

### Gotchas
- `send_command` is called from rule code that may run in a worker thread (auth check): use `call_soon_threadsafe` and `rt.loop`.
- Token comparison must be `secrets.compare_digest` (via `token_ok`).
- The agent accepts no inbound connections; commands only flow over this socket (contract §17).
- Contract has no `response.resume`; resume maps to `response.release` with `data.cmd="resume"` (listed as a new name in the card report).

### If blocked
C's agent not ready: use the fake agent above; C builds against a fake server until this merges.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.1 · CI workflow `ci.yml` + job `test`
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.2 (at least one test exists) · **Blocks:** B6.2-B6.9, B4.2
**Covers (old IDs):** B6.1
**Read first:** role B §B-6; R3, R9

### Goal
Every push and PR runs the whole test suite on Linux in under 3 minutes. CI only builds, lints and tests (R9: no deploy/release/publish jobs).

### Files
- Create: `.github/workflows/ci.yml`
- Do NOT touch: anything else. Do not add a CD workflow.

### Interface (exact)
Workflow file `.github/workflows/ci.yml`:
```yaml
name: CI
on:
  push:
  pull_request:
permissions:
  contents: read
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
jobs:
  test:
    name: test
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: backend/requirements.txt
      - run: pip install -r backend/requirements.txt
      - run: pytest
```
Job name `test` is the status check name used for branch protection (B6.4). Plain `pytest` (R3; `pytest.ini` supplies the paths).

### Steps
1. Create the file exactly as above. 2. Push the branch and open the PR; watch the run on the Actions tab. 3. If `pytest` exits 5 ("no tests collected"), the dependency on B1.2 is not merged: merge B1.2 first.

### Acceptance criteria (all must pass)
- [ ] `python -c "import yaml;d=yaml.safe_load(open('.github/workflows/ci.yml'));assert d['permissions']=={'contents':'read'};assert 'test' in d['jobs']"` exits 0 (note: PyYAML parses the key `on` as boolean `True`; that is fine).
- [ ] The PR's `test` check is green on GitHub.
- [ ] No job in the file contains `deploy`, `publish`, `release` or `pages` (R9): `grep -ciE "deploy|publish|pages" .github/workflows/ci.yml` prints `0`.

### How to test without hardware
Push and read the Actions run.

### Out of scope
Lint (B6.2), dashboard job (B6.3), scenario job (B6.5), branch protection (B6.4 HUMAN step).

### Gotchas
- `permissions: contents: read` is required (R9).
- Every later job is appended under `jobs:` in this same file; keep two-space indentation.

### If blocked
pytest import errors in CI that pass locally: check `pytest.ini` `pythonpath` and that the file is committed.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.2 · CI job `lint` (ruff, errors only)
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B6.1 · **Blocks:** B6.4
**Covers (old IDs):** B6.2
**Read first:** role B §B6.2

### Goal
Catch syntax errors, undefined names and unused imports in every role's Python, with no style rules.

### Files
- Modify: `.github/workflows/ci.yml` (add job)
- Do NOT touch: other files. Do not add `ruff.toml` style rules.

### Interface (exact)
```yaml
  lint:
    name: lint
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install ruff
      - run: ruff check --select E9,F .
```
The local command is identical: `ruff check --select E9,F .`.

### Steps
1. Add the job. 2. Run the command locally (`pip install ruff`); fix real findings in **B's own files only**; for other roles' files, do not edit: open an issue/ping the owner in chat and, if blocking, add a per-file ignore comment `# noqa: F401` only in B's files.

### Acceptance criteria (all must pass)
- [ ] `ruff check --select E9,F .` exits 0 locally.
- [ ] A throwaway commit with `import os` unused makes the `lint` check red, removing it makes it green (verify once, do not merge the bad commit).
- [ ] `lint` appears as a separate green check on the PR.

### How to test without hardware
Local ruff + CI.

### Out of scope
Style rules (E/W/I...), formatting.

### Gotchas
- `F401` flags unused imports in `__init__.py` re-exports: use `__all__` or `# noqa: F401` there.
- `firmware/build/` is not Python; ruff ignores non-`.py` files.

### If blocked
If another role's code fails lint on `main`, message the owner; do not silence globally.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.3 · CI job `dashboard` + `tools/ci/check_dashboard.py`
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B6.1, B2.1 · **Blocks:** B6.4
**Covers (old IDs):** B6.3
**Read first:** role B §B6.3; Conventions (dashboard rules)

### Goal
Dashboard JS syntax errors and external (CDN) links fail the build, because the venue Wi-Fi may be down.

### Files
- Create: `tools/ci/check_dashboard.py`, `tools/tests/test_check_dashboard.py`
- Modify: `.github/workflows/ci.yml` (add job)

### Interface (exact)
`tools/ci/check_dashboard.py`: `def find_external_refs(html_path: Path) -> list[tuple[int, str]]` returns `(line_no, offending_text)` for every `src=` or `href=` attribute value starting with `http://`, `https://` or `//` in `dashboard/*.html` (regex `(?:src|href)\s*=\s*["'](?:https?:)?//`); `main() -> int` scans every `dashboard/*.html`, prints `file:line: external reference` per hit, returns 1 if any else 0 (prints `dashboard OK` on success).
Job:
```yaml
  dashboard:
    name: dashboard
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - run: python tools/ci/check_dashboard.py
      - run: find dashboard -name '*.js' -not -path '*/node_modules/*' -print0 | xargs -0 -n1 node --check
      - run: node --test dashboard/tests
```
`dashboard/package.json` (`{"type":"module"}`, from B2.1) makes `node --check` treat `.js` files as ES modules.

### Steps
1. Write the script + tests (use `tmp_path` HTML strings: one with `<script src="https://cdn.x/y.js">` → hit; one with `<a href="sensing.html">` → no hit; protocol-relative `//cdn.x` → hit). 2. Add the job. 3. Run the three commands locally.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_check_dashboard.py -q` → pass.
- [ ] `python tools/ci/check_dashboard.py` prints `dashboard OK`, exit 0, on `main`.
- [ ] Adding `<script src="https://cdn.jsdelivr.net/x.js"></script>` to `dashboard/index.html` makes it exit 1 with `dashboard/index.html:<line>: external reference`.
- [ ] A deliberate syntax error in `dashboard/js/store.js` makes the `node --check` step fail (verify locally, do not commit).

### How to test without hardware
Local commands; CI run.

### Out of scope
Playwright smoke test (B6.12).

### Gotchas
- `<a href="https://github.com/...">` links in the dashboard also fail the check; keep external links out of the dashboard (link text only) or discuss. The contract requires the page to work offline.
- A's `dashboard/sensing.js` is checked too; if it uses CommonJS `require` it fails: tell A.

### If blocked
No node on a dev laptop: CI still runs it; `tools/check.*` skips node steps with a warning (B6.4).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.4 · `tools/check.sh` + `tools/check.ps1` + CI badge + branch protection
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B6.1, B6.2, B6.3 · **Blocks:** everyone's PRs (R7)
**Covers (old IDs):** B6.4
**Read first:** role B §B6.4 and "Keep CI fast"; contract §7 step 2

### Goal
One local command mirrors CI so nobody pushes a red build.

### Files
- Create: `tools/check.sh`, `tools/check.ps1`
- Modify: `README.md` (add badge line and "Before every PR run `tools/check.ps1` / `tools/check.sh`")

### Interface (exact)
Both scripts run, in order, stopping at the first failure:
1. `pytest`
2. `ruff check --select E9,F .` (if `ruff` is not installed: print `ruff missing: pip install ruff` and exit 1)
3. `python tools/ci/check_dashboard.py`
4. `node --check` on every `dashboard/**/*.js` (if `node` is not installed: print `WARNING: node missing, dashboard JS not checked (CI will check)` and continue)
5. `node --test dashboard/tests` (same node-missing rule)
Final line on success: `ALL CHECKS PASSED`. `tools/check.sh`: `#!/usr/bin/env bash`, `set -euo pipefail`, `PY="${PYTHON:-python3}"`, run from the repo root (`cd "$(dirname "$0")/.."`). `tools/check.ps1`: `$ErrorActionPreference="Stop"`, `Set-Location (Split-Path $PSScriptRoot)`, uses `.venv\Scripts\python.exe` when it exists else `py`, checks `$LASTEXITCODE` after each native command. When B6.5-B6.8 land they append their steps to both scripts (each card says so).
README badge (exact): `![CI](https://github.com/mnaomii/polihack-v20/actions/workflows/ci.yml/badge.svg)`.

### Steps
1. Write both scripts. 2. `chmod +x tools/check.sh` (`git update-index --chmod=+x tools/check.sh`). 3. Run `bash tools/check.sh` on Linux.

### Acceptance criteria (all must pass)
- [ ] `bash tools/check.sh` ends with `ALL CHECKS PASSED` on a clean `main`.
- [ ] Breaking a Python file with a syntax error makes the script exit non-zero at step 2 (try, then revert).
- [ ] `pwsh -NoProfile -Command "[void][System.Management.Automation.Language.Parser]::ParseFile('tools/check.ps1',[ref]\$null,[ref]\$e); if(\$e){exit 1}"` exits 0 when `pwsh` exists (else HUMAN step: run `tools\check.ps1` once on Windows).
- [ ] README contains the badge line above.

### How to test without hardware
Run the scripts.

### HUMAN steps
Repo admin, GitHub web UI: Settings → Branches → Add rule for `main` → check "Require status checks to pass before merging" and select `test`, `lint`, `dashboard` → Save. (Auto-merge is allowed and expected; do NOT add any deploy; R9.) Tell the team in chat when done.

### Out of scope
Scenario and contract checks (added by B6.5/B6.6).

### Gotchas
- Contract §7 says "until they exist, `pytest backend/tests`": after this merges, tell the team to use the scripts.
- The scripts call plain `pytest` (R3).

### If blocked
Branch protection needs admin rights: ask the repo owner (T1).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.5 · `engine.py`: `Rule`, `RuleContext`, `Decision`, `RuleEngine`, auth merge
**Role:** B (Platform) · **Priority:** must · **Size:** L · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.3, B1.4, B1.6 · **Blocks:** B1.7b, B4.1, B1.9b, B5.1; A4.1, C and D rules
**Covers (old IDs):** B1.5
**Read first:** contract §13 (all), §11.2 (alerts), §24.2; role B §B1.5

### Goal
The rule engine every other role plugs rules into, exactly as contract §13 says, including the fail-closed auth decision.

### Files
- Create: `backend/bvl/core/engine.py`, `backend/tests/test_engine.py`
- Modify: `backend/app.py` (build `rt.engine`, `bus.attach_engine_queue`, start the consumer task)
- Do NOT touch: `backend/bvl/rules/*` (other roles' rules)

### Interface (exact)
```python
@dataclass
class Decision:
    decision: str      # "allow" | "deny"  (ValueError otherwise)
    reason: str

class Rule:
    name: str = "base"
    subscribes: tuple[str, ...] = ()
    def on_event(self, ev: dict, st: "RoomState", ctx: "RuleContext") -> None: ...
    def on_tick(self, now: float, st: "RoomState", ctx: "RuleContext") -> None: ...
    def on_auth_check(self, req: dict, st: "RoomState", ctx: "RuleContext") -> "Decision | None": ...

class RuleContext:
    def now(self) -> float
    def emit(self, type, *, severity, title, layer=None, zone=None, host=None, data=None, related=()) -> dict
    def alert(self, type, *, severity, title, explanation, response, csf, zone=None, host=None, data=None, related=()) -> dict
    def command(self, host, cmd, args=None, reason="") -> str
    def recent(self, type_prefix, within_s, **match) -> list[dict]
    def config(self, rule_name) -> dict
    def cooldown(self, key, seconds) -> bool
    emitted: list[dict]            # events emitted through this context (used for alert_id)

class RuleEngine:
    def __init__(self, rt, rules: list[Rule]): ...
    async def run(self) -> None                       # consumes the bus queue, calls handle()
    def handle(self, ev: dict) -> None                # route one event to subscribed rules
    def tick(self, now: float) -> None                # on_tick of every rule
    async def auth_check(self, req: dict) -> dict     # -> {"decision","reason","alert_id"?}
```
Behaviour:
- Routing: a rule gets `ev` when `ev["type"] in rule.subscribes` or any `s` in `subscribes` with `s.endswith(".")` and `ev["type"].startswith(s)`. `subscribes=()` → no events (tick only).
- Every rule call (`on_event`, `on_tick`, `on_auth_check`) is wrapped in `try/except Exception`: publish `system.rule_error {rule, error: str(e)}` (severity medium, source `engine`, title `Rule <name> crashed: <short>`), throttled to one per `(rule, error)` per 5 s; the rule keeps running and the engine continues. A global `threading.RLock` serialises all rule calls.
- `ctx.emit`: `make_event(..., source=f"rule:{rule.name}")` → `validate_event` → `bus.publish`; append to `ctx.emitted`; return the event.
- `ctx.alert`: type must start with `alert.`; severity >= `medium`; builds `data = {**(data or {}), "explanation": explanation, "response": response, "csf": csf}`; `bvl.csf.check(csf)` runs through `validate_event` (unknown id → `ValueError`, which the wrapper turns into `system.rule_error`); layer = layer of the first related event found by `bus.get(id)` else `system`.
- `ctx.command` → `rt.hub.send_command(host, cmd, args, reason)`; if `rt.hub is None` publish `response.failed {cmd, host, error:"no agent hub"}` and return `""`.
- `ctx.recent` → `bus.recent`; `ctx.config(name)` → deep copy of `rt.rules_cfg.get(name, {})`; `ctx.cooldown(key, seconds)` → keyed by `(rule.name, key)`; returns True and stores `now` when `now - last >= seconds` (or never used), else False.
- `auth_check(req)`: build a fresh `RuleContext` per call; run each rule's `on_auth_check` in a worker thread via `asyncio.wait_for(asyncio.to_thread(self._auth_sync, req), timeout=0.3)`; merge: **any `deny` → deny** (reason = reason of the first deny, in rule order); else `allow` (reason of the first allow, else `"no rule objected"`); **fail closed**: any exception of the engine itself, or the 0.3 s timeout → `{"decision":"deny","reason":"policy engine error"}`. A single rule raising is a rule error (reported, the rule gives no opinion) — it does not by itself cause deny; only engine-level failure and timeout do. Then publish `auth.login` (`source "engine"`, host = `req.get("host_hint")`, `severity` info for allow / medium for deny, title `Login <allow|deny>: <user> from <source_ip>`, `data {user, source_ip, kind, decision, reason}`); for deny also `response.deny_login` (`data {user, source_ip, reason, csf:["RS.MI-01"]}`, severity medium, `related=[login id]`). `alert_id` = `id` of the first `alert.*` in `ctx.emitted` during the call, else omitted.

### Steps
1. Implement `engine.py`. 2. Wire in `create_app`: `from bvl.rules import RULES` (guarded), `rt.engine = RuleEngine(rt, RULES)`, `bus.attach_engine_queue(asyncio.Queue(maxsize=10000))`, task `await rt.engine.run()` on startup.
3. `test_engine.py` (use a `FakeBus`-free setup: real `EventBus` + `RoomState`, `asyncio.run` in tests, no pytest-asyncio): (a) dummy rule subscribed to `"zone."` raises an `alert.ghost`-typed alert (with `csf=["DE.CM-02"]`; skip the csf check by monkeypatching if `bvl.csf` missing) on `zone.enter` and the alert event is in the bus with `data.explanation`; (b) `ctx.cooldown("k", 30)` True then False then True after the fake clock advances 31 s; (c) a rule that raises in `on_event` produces exactly one `system.rule_error` (second identical error within 5 s adds none) and a second rule still receives the same event; (d) auth merge: rules returning `[None, Decision("allow","a"), Decision("deny","d")]` → deny with reason `d`; `[Decision("allow","a"), None]` → allow `a`; `[None]` → allow `no rule objected`; (e) a rule whose `on_auth_check` sleeps 0.5 s → result deny `policy engine error` within 0.4 s; (f) after a deny, bus holds `auth.login` (decision deny) and `response.deny_login`; (g) a rule's `ctx.alert` during auth check → result has `alert_id`; (h) prefix match `"alert."` vs exact type.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_engine.py -q` → all pass with cases (a)-(h).
- [ ] `pytest` passes.
- [ ] Contract §13.1-13.3 names match exactly (`Rule`, `RuleContext`, `Decision`, method names, argument names).

### How to test without hardware
pytest; later `tools/inject.py` + any registered rule.

### Out of scope
The HTTP route `/api/auth/check` (B1.7b), rule registration (B4.1), writing real rules (A, C, D).

### Gotchas
- Rules never block or sleep: the engine runs them on the loop thread; only `on_auth_check` runs in a worker thread.
- Alerts should be created with `ctx.alert`; if a rule uses `ctx.emit` for an `alert.*` type, `validate_event` still enforces `explanation`, `response` and `csf`.
- `time` comes from `rt.clock` only.

### If blocked
`bvl.csf` (D6.2) missing: csf validation skipped (B1.2 guard); tests that need real ids use `importorskip`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.10 · Body-check enrichment
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.3, B1.4 · **Blocks:** B2.12, B2.13, C's and D's body-based rules (they read `data.body_check`)
**Covers (old IDs):** B1.10
**Read first:** contract §11.1 "Body-check enrichment"; role B §B1.10

### Goal
Every digital event carries the room's opinion at the moment it arrived, powering the Logs vs Body view.

### Files
- Create: `backend/bvl/core/enrich.py`, `backend/tests/test_body_check.py`
- Modify: `backend/app.py` (register `bus.add_enricher(make_body_check_enricher(rt.state))`)

### Interface (exact)
```python
def make_body_check_enricher(state: RoomState) -> Callable[[dict], None]
```
For every event with `layer == "digital"` set `ev["data"]["body_check"] = {"zone": zone, "body": body, "sensing": sensing}` where `zone = state.zone_for(host=ev.get("host"), user=ev["data"].get("user"))`, `body = state.body_in(zone)` if `zone is not None` else `None`, `sensing = state.snapshot()["sensing"]`. Events of other layers are untouched. Runs as a bus enricher, i.e. before rules, recorder and `/ws/ui` (B1.3 order). Producer-supplied `body_check` is overwritten (also stripped by `complete_incoming`).

### Steps
1. Implement. 2. Test (`hosts_cfg` = contract §15 example): (a) with `RoomState` in sim mode and desk empty, `bus.publish(make_event("auth.attempt", source="portal", title="t", data={"user":"ana","source_ip":"192.168.43.23","kind":"web","password_ok":True}))` → `ev["data"]["body_check"] == {"zone":"desk","body":False,"sensing":"ok"}`; (b) after `state.apply_event` of a `zone.enter` desk, the same → `body: True`; (c) `auth.attempt` for user `mallory` → `{"zone":None,"body":None,"sensing":"ok"}`; (d) `usb.inserted` with `host="DESK-01"` → zone `desk`; (e) a `zone.enter` event has no `body_check`; (f) after a sim `alert.sensing_blinded` event → `sensing == "blinded"`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_body_check.py -q` → all pass (a)-(f).
- [ ] Live check: sim mode; `py tools\inject.py auth.attempt --data "{\"user\":\"ana\",\"source_ip\":\"192.168.43.23\",\"kind\":\"web\",\"password_ok\":true}"` then `curl -s "$BASE/api/events?since=0&limit=1"` shows `"body_check":{"zone":"desk","body":false,"sensing":"ok"}`; after `py tools\inject.py zone.enter --zone desk` a new `auth.attempt` shows `"body":true`.

### How to test without hardware
Sim mode (B1.7c) or `state.set_mode("sim")` in tests.

### Out of scope
The dashboard view (B2.12).

### Gotchas
- The enricher must look at state BEFORE the event itself is applied (it does, because listeners run after enrichers).
- `data.body_check` is read-only for everybody else.

### If blocked
none (pure Python).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.7b · API part b: ingest, auth/check, control endpoints, config, csf
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.5, B1.1 · **Blocks:** B2.3, B2.6, B2.8, C's portal, A's replay tool
**Covers (old IDs):** B1.7 (part b)
**Read first:** contract §12.1, §13.3; role B §B1.7

### Goal
All remaining REST endpoints of contract §12.1 except `mode` (B1.7c), `preflight` (B5.1) and the two already done (`lock`/`release` in B1.6).

### Files
- Modify: `backend/bvl/core/api.py`; Create: `backend/tests/test_api_b.py`
- Do NOT touch: A's sensing code (call it through `rt.sensing` only)

### Interface (exact)
All POST routes need the Bearer token (401 otherwise). JSON bodies:
| Route | Request body → response |
|---|---|
| `POST /api/ingest/lines` | `{"lines": ["CSI,...", ...], "origin": "replay"}` → `{"accepted": <n>}` (n = lines for which `rt.ingest.feed_line(line, origin=origin)` returned True; `origin` default `"replay"`) |
| `POST /api/auth/check` | `{"user": str, "source_ip": str, "kind": "web"\|"api"\|"windows", "host_hint": str?}` → `{"decision": "allow"\|"deny", "reason": str, "alert_id": str?}` (calls `await rt.engine.auth_check(req)`; invalid body → 422; engine missing → deny `policy engine error`) |
| `GET /api/state` | (B1.7a) |
| `POST /api/control/arm` / `POST /api/control/disarm` | none → state snapshot; publishes `system.armed {armed, by:"operator"}` (severity info, source `operator`) |
| `POST /api/control/calibrate_empty` | `{"seconds": 30}` → `{"ok": true}`; runs `rt.sensing.calibrate_empty(seconds)` as a background task; `503 {"detail":"sensing not available"}` if `rt.sensing is None` |
| `POST /api/control/calibrate_zone` | `{"zone": str, "seconds": 20}` → `{"ok": true}` (same, `rt.sensing.calibrate_zone`) |
| `POST /api/control/reset_count` | none → state snapshot; calls `rt.sensing.reset_count()` if present; in sim mode `state.reset_sim()` |
| `POST /api/control/channel` | `{"channel": 1-13}` → `{"ok": true}`; calls `rt.ingest.broadcast_command(f"CH {c}")` (A2.2's name; `IngestGlue` forwards it to A's serial source); 503 if unavailable |
| `POST /api/control/record` | `{"action":"start","scenario":"s1-normal"}` or `{"action":"stop"}` → `{"ok":true,"file":"recordings/s1-normal-213045.jsonl"}` (stop: `file` of the finished recording). `scenario` must match `^[a-z0-9-]{1,40}$` (else 422). Delegates to A's raw recorder via `rt.ingest.record(action, scenario) -> str \| None` (A6.1 writes `recordings/<scenario>-<HHMMSS>.jsonl`); if `rt.ingest` has no `record` method → 503 `{"detail":"recorder not available"}`. Contract §12.1 |
| `GET /api/config/room` | → contents of `config/room.yaml` as JSON; 404 `{"detail":"room.yaml missing"}` if absent |
| `GET /api/csf` | → `bvl.csf.as_dict()` = `{"functions", "categories", "subcategories"}` (D6.2, contract §12.1); if `bvl.csf` missing → `{"functions":{"GV":"Govern","ID":"Identify","PR":"Protect","DE":"Detect","RS":"Respond","RC":"Recover"},"categories":{},"subcategories":{}}` |
| `POST /api/radio/aps` | `{"aps": [{"ssid", "bssid_hash", "known", "channel"}]}` → `{"ok": true}`; replaces `state.radio["aps"]` (add `RoomState.set_radio_aps(aps)`; `snapshot()["radio"]` returns it). Sent by D's AP scanner every scan (D4.3a, contract §12.1); 422 if `aps` is not a list |
| `WS /ws/sensing` | mount A's debug socket: `app.add_api_websocket_route("/ws/sensing", make_sensing_ws(rt.sensing))` from `bvl.sensing.debug_ws` (A5.3, contract §12.2); skip with a log line if that module or `rt.sensing` is missing |
Curl:
```
curl -s -X POST $BASE/api/auth/check -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" \
  -d '{"user":"ana","source_ip":"192.168.43.23","kind":"web"}'
# no rule objects -> {"decision":"allow","reason":"no rule objected"}
curl -s -X POST $BASE/api/control/arm -H "Authorization: Bearer $BVL_TOKEN"        # -> state with "armed":true
curl -s -X POST $BASE/api/control/record -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"action":"start","scenario":"s1-normal"}'   # -> {"detail":"recorder not available"} (503) until A6.1 exists
curl -s -X POST $BASE/api/ingest/lines -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"lines":["HB,0,1,1,1,1,1,1,11,esp32,0.1"],"origin":"replay"}'   # -> {"accepted":0} until A's pipeline exists
```

### Steps
1. Add routes. 2. Tests with TestClient and a dummy rule list (`RuleEngine(rt, [DenyAll()])`): auth/check deny; allow; 422 on a bad `kind`; arm/disarm toggles `armed` in `/api/state` and publishes `system.armed`; ingest with `rt.ingest` stubbed (`feed_line` returns True) → `accepted == n`; `config/room` 404 then 200 with a tmp `room.yaml`; `/api/csf` fallback shape; `POST /api/radio/aps` with one AP → `GET /api/state` has it under `radio.aps`; calibrate with `rt.sensing=None` → 503.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_api_b.py -q` → all pass.
- [ ] The three curl commands above give the stated outputs.
- [ ] `pytest` passes.

### How to test without hardware
TestClient + curl.

### Out of scope
Mode switching (B1.7c), preflight (B5.1), lock/release (B1.6).

### Gotchas
- `/api/auth/check` must never raise a 500: any exception → `{"decision":"deny","reason":"policy engine error"}` (fail closed; contract §13.3).
- `calibrate_*` are long-running: return immediately, run in a background task, never block the request.

### If blocked
A's `SensingEngine` absent: the 503 path is the expected behaviour.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.7c · API part c: mode switching (`live` / `replay` / `sim`)
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.7b · **Blocks:** B1.9b, B2.6, B1.10 live check
**Covers (old IDs):** B1.7 (part c)
**Read first:** contract §12.1 (`/api/control/mode`), §14 (`sensing` states); role B §B1.7

### Goal
Switch the backend between live hardware, replay of a recording, and sim (injected events only), visibly and honestly.

### Files
- Modify: `backend/bvl/core/api.py`, `backend/bvl/core/ingest_glue.py`; Create: `backend/tests/test_mode.py`

### Interface (exact)
```
curl -s -X POST $BASE/api/control/mode -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"mode":"sim"}'
# -> {"mode":"sim"}
curl -s -X POST $BASE/api/control/mode -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"mode":"replay","file":"recordings/normal.jsonl"}'
```
- Body `{"mode": "live"|"replay"|"sim", "file": str?}`; `file` required for `replay` (422 otherwise) and must be a path **inside** `<root>/recordings/` (reject `..`/absolute paths outside → 422).
- Order: `await rt.ingest.set_mode(mode, file)` (live → serial sources on; replay → serial paused + A's replay source started with `file`; sim → serial paused), `rt.state.set_mode(mode)`, `rt.state.reset_sim()` when entering sim, then publish `system.mode {mode}` (layer system, severity info, source `operator`, title `Mode: <MODE>`). Response `{"mode": mode}`.
- `GET /api/state` shows `"mode"`. In `replay`, A's fragment reports `sensing: "replay"`.
- Environment variable `BVL_START_MODE` (`live`|`sim`, default `live`) sets the initial mode in `create_app` (used by CI B6.5: `BVL_START_MODE=sim`).

### Steps
1. Implement route + startup mode. 2. Tests: sim → `/api/state` mode `sim` and a `system.mode` event; `replay` without `file` → 422; `file="../secret"` → 422; `BVL_START_MODE=sim` boots in sim; after `zone.enter` in sim the state zone is occupied; switching back to `live` stops sim-zone updates (further `zone.enter` events do not change zones).

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_mode.py -q` → all pass.
- [ ] Inject → show: set sim, run `py tools\inject.py zone.enter --zone desk`; `curl -s $BASE/api/state` shows `"mode":"sim"` and `"zones":{... "desk":{"occupied":true ...}}`.
- [ ] `pytest` passes.

### How to test without hardware
curl + inject.

### Out of scope
Dashboard mode selector (B2.6); A's replay source itself (A2.5).

### Gotchas
- Mode changes are dashboard-confirmed actions (B2.6); the API itself is not interactive.
- The dashboard must show REPLAY/SIM loudly (B2.5): honesty on stage.

### If blocked
A's `IngestPipeline.set_mode` not there yet: `IngestGlue.set_mode` logs and the mode still changes in B's state.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B4.1 · Guarded rule registration in `bvl/rules/__init__.py`
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.5 · **Blocks:** B1.9b, B6.5
**Covers (old IDs):** B4.1
**Read first:** contract §13.1 (the `RULES` list); role B §B4.1

### Goal
Rules from A, C, D appear in `RULES` as their files land; a missing or broken rule file never stops the backend.

### Files
- Modify: `backend/bvl/rules/__init__.py` (the only file of other roles' folder that B edits); Create: `backend/tests/test_rules_registry.py`

### Interface (exact)
Table in the file: `_RULE_TABLE = [...]` of `(module, class)` tuples, **one tuple per line**, in contract §13.1 order (`tamper`, `badge_vs_body`, `usb_vs_body`, `radio`, `login_vs_body`, `exfil`, `bruteforce`). This card adds lines only for rule files already on `main`; **every later rule PR adds exactly its own one line** (e.g. `    ("exfil", "ExfilRule"),`) and changes nothing else in the file (contract §7, §13.1). You resolve merge conflicts in this file. For each tuple: `importlib.import_module("bvl.rules."+module)` then `getattr(mod, cls)()`; on `ImportError`/`AttributeError`/any exception during import or construction → `logging.getLogger("bvl").warning("rule %s not loaded: %s", name, e)` and continue. `RULES` is the resulting list; `LOAD_ERRORS: dict[str, str]` records failures (rule name -> error text); it is only logged and exposed as `rules_loaded` (B6.5), nothing else reads it.

### Steps
1. Implement. 2. Test: monkeypatch `_RULE_TABLE` with a module that does not exist → `RULES == []` and `LOAD_ERRORS` has that key, import does not raise; monkeypatch `importlib.import_module` to return a fake module with a `TamperRule` class → `RULES` has one element named by its `name`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_registry.py -q` → pass.
- [ ] Start the backend with no rule files: log lines `rule tamper not loaded: ...` appear, server stays up.
- [ ] `pytest` passes.

### How to test without hardware
pytest.

### Out of scope
Writing rules.

### Gotchas
- Re-evaluating `RULES` at import time means tests reload the module (`importlib.reload`).
- Do not catch `KeyboardInterrupt`; catch `Exception`.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.9b · `sim.py` scripted scenarios + `POST /api/sim/scenario` + `inject.py --scenario`
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.9a, B1.5, B1.7c · **Blocks:** B2.9, B6.5, B4.4; C's and D's sim tests
**Covers (old IDs):** B1.9 (part b: sim mode scenarios)
**Read first:** contract §2, §20 (demo script), §11.2; role B §B1.9; role D D3.3 (`ghost_usb`)

### Goal
Scenarios 1-7 can be replayed in sim mode with one command or one dashboard button; this is the C2 gate ("scenarios 1-5 work end-to-end in sim mode").

### Files
- Create: `backend/bvl/core/sim.py`, `backend/tests/test_sim.py`
- Modify: `backend/bvl/core/api.py` (two routes), `backend/bvl/core/engine.py` (add `RuleEngine.reset_cooldowns()` clearing the cooldown map), `tools/inject.py` (`--scenario`, `--list-scenarios`, `--wait`)

### Interface (exact)
```python
SCENARIOS: dict[str, dict]     # name -> {"description": str, "steps": list[dict]}
def scenario_duration(name: str) -> float        # max "at" of the steps + 1.0
async def run_scenario(rt, name: str) -> None    # executes steps with asyncio.sleep between them
```
Step kinds (each has `"at"` = seconds from scenario start): `{"at", "kind":"reset"}` (calls `rt.state.reset_sim()`, `rt.engine.reset_cooldowns()`, and `ledger.reset()` if `rt.state.extras.get("badge_ledger")` exists); `{"at","kind":"event","event":{...}}` (`rt.emit(event)`); `{"at","kind":"auth_check","req":{...}}` (`await rt.engine.auth_check(req)`, result ignored); `{"at","kind":"lines","lines":[...],"spread_s":float}` (`rt.ingest.feed_line(line, origin="sim")` evenly spread).
Scenarios (all start with `reset` at 0.0; common event keys: `source`, `title`, `severity="info"`):
| name | steps (at, what) | Expected by rules (contract §20) |
|---|---|---|
| `normal` | 0.5 `badge.swipe` `{holder:"Ana",authorized:true,known:true,uid_hash:"demo-ana"}` source `badge`; 1.5 `door.cross` `{direction:"in",confidence:0.9,occupancy_after:1}`; 3.0 `zone.enter` zone `desk` `{confidence:0.85}`; 4.0 `auth.unlock` host `DESK-01` `{user:"ana"}` source `agent:DESK-01`; 5.0 `auth.attempt` `{user:"ana",source_ip:"192.168.43.21",kind:"web",password_ok:true}` source `portal`; 5.5 auth_check `{user:"ana",source_ip:"192.168.43.21",kind:"web"}` | no `alert.*` at all; `auth.login` allow |
| `tailgate` | 0.5 swipe Ana (as above); 1.5 `door.cross` in `occupancy_after:1`; 3.5 `door.cross` in `occupancy_after:2` | `alert.tailgate` |
| `empty_room` | 0.5 `auth.attempt` `{user:"ana",source_ip:"192.168.43.23",kind:"web",password_ok:true}`; 1.0 auth_check `{user:"ana",source_ip:"192.168.43.23",kind:"web"}` | `auth.login` deny, `alert.login_no_body`, `response.lock` |
| `ghost_usb` | 0.5 `door.cross` in `occupancy_after:1` (no badge); 2.5 `zone.enter` desk; 4.5 `usb.inserted` host `DESK-01` `{drive:"E:",kind:"storage",volume_label:"DEMO-STICK",volume_serial_hash:"demo0001"}` | `alert.ghost`, `alert.usb_intrusion`, `response.lock` |
| `blind` | 0.5 `alert.sensing_blinded` severity `high`, source `rule:tamper`, title `Sensing blinded: node 2 (simulated)`, data `{node:2, reason:"shielded", explanation:"Node N2 stopped hearing its neighbours: someone may be covering or jamming the sensor. Losing visibility is treated as an intrusion signal.", response:"alert only", csf:["DE.CM-02","PR.IR"]}` | `alert.sensing_blinded` (state sensing becomes `blinded`) |
| `exfil` | 0.5 `net.upload_spike` host `DESK-01` source `agent:DESK-01` `{pid:4242,process:"python.exe",exe:"C:\\Python312\\python.exe",remote_ip:"192.168.43.23",remote_port:9000,rate_bps:5000000,bytes_total:20000000,allowlisted:false}` | `alert.exfiltration`, `response.suspend`, `response.isolate` |
| `radio` | 0.5 `lines` 35 simulated lines over `spread_s=3.0`: `MGMT,1,<ts_us>,DEAUTH,-45,ff:ff:ff:ff:ff:ff,02:00:00:00:00:01,02:00:00:00:00:01,7` (`ts_us` increasing by 85000 per line); 4.0 `radio.rogue_ap` source `radio` `{ssid:"BVL-Corp",bssid_hash:"ffeeddcc",channel:6,security:"WPA2",expected_bssids:["a1b2c3d4"]}` | `alert.deauth_flood`, `alert.rogue_ap` |
Routes (contract §12.1): `GET /api/sim/scenarios` (no token) → `{"scenarios":[{"name","description","duration_s"}]}`; `POST /api/sim/scenario` (token) body `{"name":"tailgate"}` → `{"started":"tailgate","duration_s":4.5}`; 404 unknown name; 409 `{"detail":"switch to sim mode first"}` if `rt.state.mode != "sim"`; 409 `{"detail":"scenario already running"}` while one runs. The run is a background `asyncio` task.
`inject.py`: `--scenario NAME` POSTs the route above, prints `started <name> (<duration_s>s)`; `--wait` sleeps `duration_s + 1.0` before returning; `--list-scenarios` prints names, one per line.
```
curl -s -X POST $BASE/api/control/mode -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"mode":"sim"}'
py tools\inject.py --scenario ghost_usb --wait
curl -s "$BASE/api/events?since=0&limit=50"      # contains alert.ghost, alert.usb_intrusion (once D's rules are registered)
```

### Steps
1. Write `sim.py` with the table as data. 2. Add routes and the `inject.py` flags. 3. Tests with a stub rule list (no other roles' rules): after `run_scenario(rt,"ghost_usb")` with `asyncio.run` and a patched `asyncio.sleep` (to run instantly) the bus contains, in order, `door.cross`, `zone.enter`, `usb.inserted`; `normal` ends with sim state `occupancy == 1` and desk occupied; `reset` clears zones; `scenario_duration("tailgate") == 4.5`; route 409s; `inject.py --list-scenarios` output includes all seven names (`httpx.MockTransport` or the TestClient).

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_sim.py -q` → all pass.
- [ ] `py tools\inject.py --list-scenarios` prints `normal tailgate empty_room ghost_usb blind exfil radio` (one per line).
- [ ] Inject → show (with the dummy rule set): run `py tools\inject.py --scenario blind --wait` → timeline gets `alert.sensing_blinded`; `curl -s $BASE/api/state` shows `"sensing":"blinded"`.
- [ ] With A/C/D rules merged: scenarios `tailgate`, `empty_room`, `ghost_usb`, `blind` produce the alerts of the table (this is the C2 gate; if a rule is missing, name its owner in the PR).
- [ ] `pytest` passes.

### How to test without hardware
Everything is injected; no hardware.

### Out of scope
Dashboard buttons (B2.9), CI scenario job (B6.5).

### Gotchas
- `ghost_usb` must be agreed with D (D3.3); if D changes the sequence, update this table and tell T2's interface list.
- Run the scenarios in sim mode only (409 otherwise): injecting `zone.enter` in live mode would not change zones and would confuse the demo.
- The `radio` lines are simulated and labelled (`origin="sim"`); say "simulated" on stage (guardrail 3, contract §18).

### If blocked
A rule is missing: scenarios still run; record the gap in `docs/integration-log.md` (B4.4).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.8 · `recorder.py`: JSONL event log
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.3 · **Blocks:** B1.8b
**Covers (old IDs):** B1.8 (without the stretch hash chain)
**Read first:** contract §11, §17 ("append-only JSONL"); role B §B1.8

### Goal
Every event is appended to `data/events-YYYYMMDD.jsonl`, so a run can be inspected and an incident report built.

### Files
- Create: `backend/bvl/core/recorder.py`, `backend/tests/test_recorder.py`
- Modify: `backend/app.py` (`rt.recorder = Recorder(root/"data"); bus.attach_recorder(rt.recorder)`; flush task already in B1.1; `shutdown` calls `close()`)

### Interface (exact)
```python
class Recorder:
    def __init__(self, data_dir: Path, clock=time.time, chain: bool = False): ...   # chain is used by B1.8b
    def write(self, ev: dict) -> None      # buffer one line: json.dumps(ev, ensure_ascii=False)
    def flush(self) -> None                # write buffer to the file and flush
    def close(self) -> None
    def path_for(self, ts: float) -> Path  # data_dir / f"events-{YYYYMMDD}.jsonl" (local date of ts)
```
`data_dir` is created if missing. One event per line, UTF-8, append mode. `write` never raises (errors are logged). The file name uses the local date of the event's `ts`.

### Steps
1. Implement. 2. Tests (`tmp_path`): write 3 events then `flush` → 3 lines, each parses back equal; events from two different dates (fake `ts` one day apart) go to two files; missing directory created; `write` after `close` does not raise; an unwritable path logs and does not raise.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_recorder.py -q` → all pass.
- [ ] Inject → show: start the backend, `py tools\inject.py zone.enter --zone desk`, wait 2 s, `cat data/events-$(date +%Y%m%d).jsonl | tail -1` contains `"type": "zone.enter"`.
- [ ] `git status` shows nothing under `data/` (it is ignored).

### How to test without hardware
pytest + inject.

### Out of scope
Hash chain (B1.8b); reading old files back into the ring buffer.

### Gotchas
- `GET /api/events` reads from the in-memory ring (B1.3), not from files.
- Flushing is done by the 1 s task in B1.1; also flush in `close()`.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.9 · Dev panel (`?dev=1`)
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.9b, B2.1 · **Blocks:** B6.12; C and D testing
**Covers (old IDs):** B2.9
**Read first:** role B §B2.9; card B1.9a/B1.9b

### Goal
A hidden panel with a button for every sim scenario and every injectable event, so C and D can test rules without a terminal.

### Files
- Create: `dashboard/js/devpanel.js`
- Modify: `dashboard/index.html` (add `<div id="dev-panel" hidden></div>`), `dashboard/app.js` (call `initDevPanel()` only when `new URLSearchParams(location.search).get("dev") === "1"`)

### Interface (exact)
`devpanel.js` exports `initDevPanel()` and the constant `DEV_EVENTS` (array of `{id, label, body}` where `body` is the exact JSON posted to `/api/events` with `api()`):
| id | label | body |
|---|---|---|
| `zone-enter-desk` | Zone enter desk | `{type:"zone.enter",source:"sensing",title:"Movement in Desk zone",zone:"desk",data:{confidence:0.85}}` |
| `zone-exit-desk` | Zone exit desk | `{type:"zone.exit",source:"sensing",title:"Desk zone empty",zone:"desk",data:{duration_s:30}}` |
| `door-in` | Door in | `{type:"door.cross",source:"sensing",title:"Door: in",data:{direction:"in",confidence:0.9}}` |
| `door-out` | Door out | same with `direction:"out"` |
| `badge-ana` | Badge Ana | `{type:"badge.swipe",source:"badge",title:"Badge: Ana",data:{holder:"Ana",authorized:true,known:true,uid_hash:"demo-ana"}}` |
| `badge-unknown` | Badge unknown | `{type:"badge.swipe",source:"badge",title:"Badge: unknown",data:{holder:"unknown",authorized:false,known:false,uid_hash:"demo-x"}}` |
| `unlock-desk01` | Unlock DESK-01 | `{type:"auth.unlock",source:"agent:DESK-01",title:"Unlock DESK-01 (ana)",host:"DESK-01",data:{user:"ana"}}` |
| `attempt-remote` | Login attempt from .23 | `{type:"auth.attempt",source:"portal",title:"Login attempt ana from .23",data:{user:"ana",source_ip:"192.168.43.23",kind:"web",password_ok:true}}` |
| `usb-desk01` | USB insert DESK-01 | `{type:"usb.inserted",source:"agent:DESK-01",title:"USB inserted E: on DESK-01",host:"DESK-01",data:{drive:"E:",kind:"storage",volume_label:"DEMO-STICK",volume_serial_hash:"demo0001"}}` |
| `upload-desk01` | Upload spike DESK-01 | the `exfil` scenario event of B1.9b |
| `rogue-ap` | Rogue AP | the `radio` scenario `radio.rogue_ap` event of B1.9b |
DOM (new names): `#dev-panel` (fixed bottom-left, max height 40 vh, scrolls); one `<button class="dev-event" data-event-id="<id>">` per row above; scenario buttons `<button class="dev-scenario" data-scenario="<name>">` created from `GET /api/sim/scenarios`; `<button id="dev-mode-sim">Set SIM mode</button>` (POST `/api/control/mode {"mode":"sim"}` after `confirm()`); `#dev-result` shows the last response (id or error) for 4 s.

### Steps
1. Implement. 2. `node --check dashboard/js/devpanel.js`. 3. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --check dashboard/js/devpanel.js` exits 0; `node --test dashboard/tests` passes (add one test that `DEV_EVENTS` ids are unique and every body has `type` and `source`).
- [ ] Without `?dev=1` there is no `.dev-event` element in the DOM; with `?dev=1`, `document.querySelectorAll('.dev-event').length === 11`.
- [ ] Click `[data-event-id="zone-enter-desk"]` → a new row with `data-type="zone.enter"` appears at the top of `#timeline` within 1 s.
- [ ] After `#dev-mode-sim`, click `[data-scenario="tailgate"]` → timeline shows `badge.swipe`, then two `door.cross` rows.

### How to test without hardware
Dashboard in a browser, backend running.

### Out of scope
Controls bar (B2.6).

### Gotchas
- Keep the panel out of the main layout so judges never see it unless `?dev=1`.
- `DEV_EVENTS` bodies must stay in sync with `tools/inject.py` examples.

### If blocked
`/api/sim/scenarios` missing: show only the event buttons.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.3 · Floor map (SVG)
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.7b, B2.1 · **Blocks:** B2.7
**Covers (old IDs):** B2.3
**Read first:** contract §9 (zones, geometry), §14, §15 (`room.yaml`); role B §B2.3

### Goal
The left panel draws the room: nodes, 6 links coloured by z-score, 4 zone polygons, the door marker and the DESK-01 laptop with lock/isolation overlays, driven by `/ws/ui` state.

### Files
- Create: `dashboard/js/map.js`
- Modify: `dashboard/js/logic.js` (add pure helpers), `dashboard/tests/logic.test.mjs`, `dashboard/app.js` (`initMap()`), `dashboard/style.css`

### Interface (exact)
`logic.js` adds (pure, tested with `node --test`):
- `DEFAULT_ROOM` = contract §15 `room.yaml` as a JS object (nodes 0-3 with `pos`, `links` list, `door {link:"0-3", side:"left"}`, four `zones` with `polygon` and `label`, `side_m: 3.0` under `room`).
- `toPx([x, y], side_m)` → `[80 + x*S, 80 + y*S]` with `S = 300 / side_m`.
- `polygonPoints(polygon, side_m)` → SVG `points` string `"x1,y1 x2,y2 ..."`.
- `linkState(link)` → `"none"` if `link` undefined or `z == null`; `"ok"` if `z < 3`; `"warn"` if `3 <= z < 5`; `"hot"` if `z >= 5` (z_off 3, z_on 5, contract §15).
- `zoneFill(zone)` → `"occupied"` if `zone.occupied`; else `"presumed"` if `zone.presumed`; else `"empty"`.
- `agentLook(agent)` → `{locked: bool, isolated: bool, status}`.
`map.js` exports `initMap()`: loads `GET /api/config/room` (on 404 or error uses `DEFAULT_ROOM`), builds the SVG inside `#floor-map` (`viewBox="0 0 460 460"`), then redraws on every state message (`onState`).
SVG ids (new names): nodes `#node-0`..`#node-3` (`<circle r="14">` with `data-status="online|offline|unknown"`; `unknown` when `state.nodes` is empty, e.g. in sim); links `#link-0-1`, `#link-1-2`, `#link-2-3`, `#link-0-3`, `#link-0-2`, `#link-1-3` (`<line>` with `data-state` from `linkState`, `stroke-width = 2 + min(z,10)*0.8`); zones `#zone-door`, `#zone-desk`, `#zone-workbench`, `#zone-rack` (`<polygon>` with `data-fill` from `zoneFill`) and labels `#zone-label-desk` etc. (text = zone `label`); `#door-marker` (a `<line>` on the left edge between 1/3 and 2/3 of the side, stroke `#ffffff`, width 8, plus text "DOOR"); `#laptop-desk01` (`<g>` at the desk polygon centroid with `data-agent="connected|disconnected|locked|isolated"`), `#laptop-lock-overlay` (🔒, `display` none unless locked), `#laptop-isolated-overlay` (text "ISOLATED", `display` none unless isolated); `#occupancy` (HTML element outside the SVG, 28 px+ bold) text = `state.occupancy`; SVG `<pattern id="hatch">` for `data-fill="presumed"`.
Colours (CSS, `[data-...]` selectors): node online `#2ecc71`, offline `#ff5252`, unknown `#7f8c8d`; link none `#555`, ok `#2ecc71`, warn `#f1c40f`, hot `#ff5252`; zone fill occupied `rgba(255,82,82,.45)`, presumed `url(#hatch)`, empty `rgba(255,255,255,.05)`; zone polygons carry a text label even when empty (never colour only).

### Steps
1. Add helpers + tests. 2. Write `map.js`. 3. CSS. 4. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes; tests include: `polygonPoints([[0,0],[3,0],[1.5,1.5]], 3)` equals `"80,80 380,80 230,230"`; `linkState({z:2.9})=="ok"`, `{z:3}=="warn"`, `{z:5}=="hot"`, `undefined=="none"`; `zoneFill({occupied:false,presumed:true})=="presumed"`.
- [ ] Inject → show (sim mode): `py tools\inject.py zone.enter --zone desk` → `document.querySelector('#zone-desk').dataset.fill === "occupied"`; `py tools\inject.py zone.exit --zone desk` → `"empty"`.
- [ ] `py tools\inject.py door.cross --data "{\"direction\":\"in\",\"occupancy_after\":2}"` → `#occupancy` text `2`.
- [ ] Lock DESK-01 with a fake or real agent (B1.6) → `#laptop-desk01` has `data-agent="locked"` and `#laptop-lock-overlay` is visible; after `release` → `data-agent="connected"`.
- [ ] All 4 nodes, 6 links, 4 zones exist in the DOM with the ids above.
- [ ] `node --check dashboard/js/map.js` exits 0.

### How to test without hardware
Sim mode + inject. In sim the links are `none` (grey) and nodes `unknown`; A's live data lights them (HUMAN check at C3).

### HUMAN steps
At C3 with live CSI: link colours change when someone walks across a link.

### Out of scope
Door arrow animation (B2.7).

### Gotchas
- Origin is node 0 top-left, x to the right, y down (contract §9); the door is on the LEFT.
- Link ids are smaller node first.
- If running out of time (role B): draw the static square and colour only zones and nodes.

### If blocked
`/api/config/room` 404 (A's `room.yaml` not merged): `DEFAULT_ROOM`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.4 · Alert card
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** B2.1, B1.7b · **Blocks:** B2.14, B3.1
**Covers (old IDs):** B2.4
**Read first:** contract §11.2 (alerts have `explanation`, `response`, `csf`), §24.3; role B §B2.4

### Goal
The right-top card always shows the latest `alert.*` with severity >= high: big title, explanation, what the system did, CSF chips, evidence, and the right buttons.

### Files
- Create: `dashboard/js/alertcard.js`
- Modify: `dashboard/js/logic.js` (+ `pickAlert`), `dashboard/tests/logic.test.mjs`, `dashboard/app.js`, `dashboard/style.css`

### Interface (exact)
`logic.js`: `pickAlert(events, ackedIds)` → the newest event whose `type` starts with `alert.` and `severityRank(severity) >= 3` and whose `id` is not in `ackedIds` (a `Set`), else `null`.
`alertcard.js` exports `initAlertCard()`, re-rendering on every new event and every state message. DOM (new names), all inside `#alert-card`: `#alert-title` (alert `title`; "No active alert" when none), `#alert-severity` (word from `SEV_WORD` + class `sev-<severity>`), `#alert-time` (`hhmmss`), `#alert-explanation` (`data.explanation`), `#alert-response` (prefix "System response: " + `data.response`), `#alert-csf` (one `<span class="csf-chip" data-csf="DE.CM-02">DE.CM-02</span>` per id in `data.csf`), `#alert-evidence` (`<ul>`; one `<li data-event-id="...">hhmmss title</li>` per id in `related` found in `store.byId`), `#alert-actions` containing `#btn-alert-release` (visible only if the alert has a `host` and `store.state.agents[host]` is `locked` or `isolated`; label `Release <host>`; click → `confirm("Release <host>?")` then `api("/api/control/release",{method:"POST",body:{host}})`) and `#btn-alert-ack` (adds the alert id to `store.ackedIds`; card returns to "No active alert" until a newer alert). The element `#alert-card` gets `data-alert-id="<id>"` and class `sev-high` or `sev-critical` (red border, pulse animation 1 s, disabled for `prefers-reduced-motion`).

### Steps
1. Add `pickAlert` + tests (acked excluded; `medium` ignored; newest wins). 2. Implement the card. 3. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes (cases above); `node --check dashboard/js/alertcard.js` exits 0.
- [ ] Inject → show:
  `py tools\inject.py alert.ghost --severity high --host DESK-01 --title "Ghost: person without badge" --data "{\"explanation\":\"Someone entered without badging in.\",\"response\":\"alert only\",\"csf\":[\"PR.AA-06\",\"DE.CM-02\",\"DE.AE-03\"]}"`
  → `#alert-title` = `Ghost: person without badge`, `#alert-explanation` = `Someone entered without badging in.`, `#alert-response` contains `alert only`, `#alert-csf .csf-chip` count = 3, `#alert-card` has class `sev-high`.
- [ ] Inject the same with `--severity medium` → the card is unchanged (still the previous alert or "No active alert").
- [ ] Click `#btn-alert-ack` → `#alert-title` = `No active alert`.
- [ ] With an agent whose `locked=true` for `DESK-01`, `#btn-alert-release` is visible with text `Release DESK-01`.

### How to test without hardware
Inject (the alert fields are validated by the backend: an alert without `explanation`/`response`/`csf` is rejected 422).

### Out of scope
CSF chip popovers (B2.8), "Incident report" button (B3.1).

### Gotchas
- Severity must appear as a word as well as colour.
- Never show raw JSON in the card; judges read it from 4 m.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.5 · Top bar status
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B2.1 · **Blocks:** B2.10, B2.11, B1.8b
**Covers (old IDs):** B2.5
**Read first:** contract §14; role B §B2.5 ("honesty matters")

### Goal
The top bar tells the room the truth: LIVE vs loud REPLAY/SIM, node health, agent state, armed, sensing state.

### Files
- Create: `dashboard/js/topbar.js`
- Modify: `dashboard/js/logic.js` (+ helpers), `dashboard/tests/logic.test.mjs`, `dashboard/app.js`, `dashboard/style.css`

### Interface (exact)
`logic.js`: `modeClass(mode)` → `mode-live` / `mode-replay` / `mode-sim`; `sensingClass(s)` → `bad` for `uncalibrated` or `blinded`, `warn` for `calibrating` or `replay`, else `ok`; `agentStatus(agent)` → `"disconnected"` if `!agent.connected`, else `"isolated"` if isolated, else `"locked"` if locked, else `"connected"`.
`topbar.js` exports `initTopbar()`, called on every state message. Elements:
- `#mode-badge`: text `LIVE`/`REPLAY`/`SIM` (uppercase of `state.mode`), class from `modeClass`, attribute `data-mode`. REPLAY = orange background `#ff9100`, SIM = magenta `#d500f9`, both 28 px bold; LIVE green text.
- `#nodes-status`: label "Nodes" + four `<span class="node-dot" data-node="0..3" data-status="online|offline|unknown">`; `unknown` when `state.nodes` has no entry (sim).
- `#agent-status`: one `<span class="agent-chip" data-host="DESK-01" data-status="<agentStatus>">DESK-01 <status word></span>` per host in `state.agents`; "Agent: none" if empty.
- `#armed-toggle`: a disabled checkbox showing `state.armed` plus the word `ARMED` or `DISARMED` (changing it is B2.6's `#btn-arm`).
- `#sensing-status`: `Sensing: <state.sensing>` with class from `sensingClass`.
- `#conn-status`: `online`/`offline` from `store.connected` (class `conn-ok`/`conn-bad`).

### Steps
1. Helpers + tests. 2. Implement. 3. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes with tests for `modeClass`, `sensingClass`, `agentStatus`; `node --check dashboard/js/topbar.js` exits 0.
- [ ] Inject → show: `curl -s -X POST $BASE/api/control/mode -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"mode":"sim"}'` → `#mode-badge` text `SIM`, class `mode-sim`.
- [ ] `py tools\inject.py --scenario blind --wait` (sim) → `#sensing-status` text `Sensing: blinded` with class `bad`.
- [ ] `curl -s -X POST $BASE/api/control/arm -H "Authorization: Bearer $BVL_TOKEN"` → `#armed-toggle` checkbox `checked` and the word `ARMED`.
- [ ] Fake agent connected (B1.6 test client) → `#agent-status` has `[data-host="DESK-01"][data-status="connected"]`.

### How to test without hardware
curl + inject as above.

### Out of scope
Controls (B2.6), link buttons (B2.11), sound (B2.10).

### Gotchas
- Mode and sensing states must never be colour only: the word is always shown.
- `uncalibrated`/`blinded` in red is the point: the operator must see it from 4 m.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B4.2 · `README.md` run instructions
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** B1.1, B6.1 · **Blocks:** B4.3
**Covers (old IDs):** B4.2
**Read first:** contract §6, §8; role B §B4.2

### Goal
Anyone (and a judge) can start everything from the README: exact commands, order, where `.env` goes.

### Files
- Modify: `README.md` · Create: none · Do NOT touch: `docs/*`

### Interface (exact)
README sections in this order: (1) one-paragraph description (contract §1) + CI badge (B6.4); (2) **Setup** (clone, `py -3.12 -m venv .venv`, `.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`, copy `.env.example` to `.env`, generate `BVL_TOKEN` and `BVL_SALT` with the command from B0.1, `.env` is never committed); (3) **Run on each laptop** table: SOC (backend `...uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000`, portal `...uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100`, AP scanner `...python radio\ap_scanner.py`, firewall rule from contract §6.2), DESK-01 (`...python agent\desk_agent.py` from an **elevated** PowerShell), ATTACKER (`tools\attack\*`, see C's docs); put "(owner's docs)" where B does not know the exact command and link the role file; (4) **Start order**: backend → portal → AP scanner → agent → open `http://<soc_ip>:8000/` → preflight; (5) **Sim mode**: how to set `BVL_START_MODE=sim` or the API call, `?dev=1`, `tools\inject.py` examples; (6) **Tests**: `tools\check.ps1` / `tools/check.sh` or plain `pytest`; (7) **Security notes**: demo-grade HTTP on an isolated LAN, token injected into the page, "in production: TLS + mutual auth" (contract §17), the repo is public: no secrets; (8) **Guardrails** link to contract §18.

### Steps
1. Write the sections; every command must be copy-pasteable. 2. Verify the backend commands yourself on Linux/Windows.

### Acceptance criteria (all must pass)
- [ ] `grep -c "tools/check" README.md` >= 1, README contains the strings `BVL_TOKEN`, `BVL_START_MODE`, `?dev=1`, `uvicorn app:app --app-dir backend`.
- [ ] Following sections 2 and 3 literally on a clean clone starts the backend and `curl -s http://localhost:8000/api/health` returns JSON containing `"ok":true,"mode":"live"`.
- [ ] `git ls-files | grep -c "^.env$"` prints `0`.

### How to test without hardware
Fresh clone in a temp dir.

### Out of scope
Pitch text; other roles' docs.

### Gotchas
- Do not paste a real token or IP-specific secrets (R4).
- Commands for C/D components must match their cards; check `docs/tasks/C-tasks.md` and `docs/tasks/D-tasks.md` before finalising, otherwise say "see role file".

### If blocked
Other roles' commands unknown: leave a clearly marked `TODO(owner)` line and tell them in chat.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B4.4 · Integration log + checkpoint run
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C2 (repeats at C1, C3, SUN10) · **Hardware:** partly (HUMAN)
**Depends on:** B1.9b · **Blocks:** none
**Covers (old IDs):** new ID for role B §B-4 intro ("you are the integrator ... keep `docs/integration-log.md`")
**Read first:** role B §B-4; contract §19 (checkpoints), §22

### Goal
At every checkpoint B runs the whole system on the SOC laptop and records what works, what is broken, and who is on it.

### Files
- Create: `docs/integration-log.md`
- Do NOT touch: other docs

### Interface (exact)
`docs/integration-log.md` starts with this header and then one section per run:
```
# Integration log (B keeps this up to date)
| When | Checkpoint | Scenario / check | Result (OK / BROKEN) | Details | Owner |
|---|---|---|---|---|---|
```
One row per check. The standard check list for each run (C1/C2/C3/SUN10 columns apply as in contract §19):
1. `tools/check.sh` green; 2. backend starts; `GET /api/health`; 3. dashboard timeline shows an injected event (C1); 4. `lock` button reaches DESK-01 (C1, HUMAN); 5. sim scenarios `normal`, `tailgate`, `empty_room`, `ghost_usb`, `blind` produce the expected alerts (C2); 6. live: scenarios 1, 3, 5 (C3, HUMAN); 7. preflight green (C3+); 8. no laptop isolated.

### Steps
1. Create the file with the header. 2. At each checkpoint: run the checklist, add rows, push the file (docs-only PR allowed) and post a 3-line summary in chat. 3. Items that are BROKEN get an owner and a one-line next step.

### Acceptance criteria (all must pass)
- [ ] File exists with the header and at least the C1 rows filled in after the C1 run.
- [ ] Every BROKEN row has an Owner.

### How to test without hardware
Items 1, 2, 3, 5 are scriptable: `tools/check.sh`, `curl $BASE/api/health`, `py tools\inject.py --scenario <name> --wait` then `curl "$BASE/api/events?since=0&limit=100"`.

### HUMAN steps
Items 4, 6, 7, 8 need people and laptops: run them with the owner (T4 ritual).

### Out of scope
Fixing other roles' bugs.

### Gotchas
- Honest status only; the team cuts stretch items first, then should items (contract §19).

### If blocked
Laptop unavailable: log "not run" with the reason.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.6 · Controls bar
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** B2.1, B1.7b, B1.7c · **Blocks:** B4.4 (HUMAN checks)
**Covers (old IDs):** B2.6
**Read first:** contract §12.1 (control endpoints); role B §B2.6

### Goal
The bottom bar runs the demo: calibrate, arm/disarm, reset count, release/lock DESK-01, change mode and channel, record. Destructive actions ask for confirmation.

### Files
- Create: `dashboard/js/controls.js`
- Modify: `dashboard/index.html` (inside `#controls`), `dashboard/app.js` (move the C1 lock wiring into `controls.js`), `dashboard/style.css`

### Interface (exact)
`controls.js` exports `initControls()` and `confirmAction(message) -> boolean` (wraps `window.confirm`). Buttons (ids are new names; `#btn-lock-desk01` already exists from B2.1):
| id | Label | Request | Confirm? |
|---|---|---|---|
| `#btn-calibrate-empty` | Calibrate empty (30 s) | `POST /api/control/calibrate_empty {"seconds":30}` | no |
| `#btn-arm` | label from `state.armed`: "Arm" / "Disarm" | `POST /api/control/arm` or `/disarm` | no |
| `#btn-reset-count` | Reset count | `POST /api/control/reset_count` | no |
| `#btn-release-desk01` | Release DESK-01 | `POST /api/control/release {"host":"DESK-01"}` | yes: "Release DESK-01 (unlock + remove isolation)?" |
| `#btn-lock-desk01` | Lock DESK-01 | `POST /api/control/lock {"host":"DESK-01"}` | no |
| `#select-mode` (options live, replay, sim) + `#btn-set-mode` | Set mode | `POST /api/control/mode {"mode":...}`; for `replay` a `prompt()` asks the recording file name under `recordings/` and sends `file: "recordings/<name>"` | yes: "Switch to <MODE> mode? The dashboard will show <MODE> loudly." |
| `#select-channel` (1-13) + `#btn-set-channel` | Set channel | `POST /api/control/channel {"channel": n}` | yes |
| `#btn-record` + `#input-scenario` (text, default `s1-normal`) | toggles "Record" / "Stop & save" | `POST /api/control/record {"action":"start","scenario":<input>}` then `{"action":"stop"}`; the toast shows the returned `file`. On 503 (A's recorder missing) fall back to client-side saving: download the events seen since start as `events-<YYYYMMDD-HHMMSS>.json` via a `Blob` link | no |
Every request shows the result in `#toast` for 4 s (`OK` or the error text). Buttons are disabled while their request is in flight.

### Steps
1. Implement. 2. Manual check with curl-equivalent verification. 3. `node --check dashboard/js/controls.js`.

### Acceptance criteria (all must pass)
- [ ] `node --check dashboard/js/controls.js` exits 0; `node --test dashboard/tests` passes.
- [ ] Click `#btn-arm` → `curl -s $BASE/api/state` shows `"armed":true` and the button label becomes `Disarm`; click again → `false`.
- [ ] Click `#btn-set-mode` with `sim` selected → a browser confirm appears; after OK `#mode-badge` text is `SIM`. Cancel → no request (check the backend log or `curl .../api/state`).
- [ ] With `?dev=1` + sim: `py tools\inject.py door.cross --data "{\"direction\":\"in\",\"occupancy_after\":3}"` then click `#btn-reset-count` → `#occupancy` text `0`.
- [ ] `#btn-release-desk01` with no agent connected → `#toast` shows `OK` (a `cmd_id`) and the timeline gets `response.failed` (`agent not connected`).
- [ ] `#btn-record` with A's recorder absent (503): click, inject 2 events, click again → a file `events-*.json` downloads containing exactly those 2 events. With A's recorder present: the toast shows `recordings/<scenario>-<HHMMSS>.jsonl` and the file exists.

### How to test without hardware
Dashboard + backend in sim mode.

### Out of scope
Zone calibration UI (A's `sensing.html`), alert card buttons (B2.4).

### Gotchas
- Confirmation only for release, mode and channel changes.
- `Record` uses `POST /api/control/record` (B1.7b), which A's raw recorder (A6.1) implements; recordings are raw serial lines, not events. The events-JSON download is only the fallback.
- Calibrate while sensing is `blinded` still posts; A's engine decides.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.12 · Logs vs Body tab
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** B2.1, B1.10 · **Blocks:** B2.13
**Covers (old IDs):** B2.12
**Read first:** contract §11.1 (`data.body_check`); role B "Logs vs Body view" diagram and mark table

### Goal
A second tab next to the timeline: 4 columns `TIME | LOG SAYS | ROOM SAYS | CHECK`, showing digital/radio/badge events with the room's opinion beside each.

### Files
- Create: `dashboard/js/logsvsbody.js`
- Modify: `dashboard/js/logic.js`, `dashboard/tests/logic.test.mjs`, `dashboard/app.js`, `dashboard/style.css`

### Interface (exact)
`logic.js` adds (pure, node-tested):
- `isLogEvent(ev)` → `ev.layer === "digital" || ev.layer === "radio" || ev.type === "badge.swipe"`.
- `logSays(ev)`: `badge.swipe` → `Badge: <holder> (authorized)` or `(denied)` by `data.authorized`; `auth.unlock` → `Unlock <host> (<user>)`; `auth.lock` → `Lock <host> (<user>)`; `auth.login` → `Login <user> from .<last octet of source_ip> (<decision>)`; `auth.attempt` → `Login attempt <user> from .<octet>`; `usb.inserted` → `USB inserted <drive> on <host>`; `usb.removed` → `USB removed <drive> on <host>`; `net.upload_spike` → `Upload <process> -> <remote_ip>`; anything else → `ev.title`. Missing field → `?`.
- `zoneName(id)` → capitalised id (`desk` -> `Desk`).
- `doorCrossings(ev, events)` → number of events in `events` with `type === "door.cross"`, `data.direction === "in"` and `ev.ts <= ts <= ev.ts + 10`.
- `roomSays(ev, events)`: `badge.swipe` → `<n> in at door` when `doorCrossings >= 1`, else `Door: no crossing`; with `data.body_check`: `sensing !== "ok"` → `Sensing <sensing>` (e.g. `Sensing blinded`); else `zone == null` → `No zone bound`; else `body === true` → `<Zone>: person`, `body === false` → `<Zone>: EMPTY`; with no `body_check` → `—`.
- `checkMark(ev, evidence = new Map(), events = [])` → `{kind, mark, label}`: `sensing !== "ok"` (when `body_check` present) → `{kind:"warn",mark:"⚠",label:"can't verify"}`; `body === true` → `{kind:"ok",mark:"✓",label:"verified"}`; `badge.swipe` with `doorCrossings === 1` → ok; otherwise `{kind:"na",mark:"—",label:""}`. (The red `bad` case is added in B2.13.)
`logsvsbody.js` exports `initLogsVsBody()`: tab switching (`#tab-timeline` / `#tab-logsvsbody` toggle the `hidden` attribute of `#panel-timeline` / `#panel-logsvsbody` and set `aria-selected`); renders rows into `#lvb-body`, newest first, max 300: `<tr class="lvb-row check-<kind>" data-event-id data-host="<host or empty>">` with cells `.lvb-time` (hhmmss), `.lvb-log`, `.lvb-room`, `.lvb-check` (mark + label, 24 px). Filters in `#lvb-filters`: `#lvb-filter-all` (default), `#lvb-filter-suspicious` (shows only rows with `check-bad`), `<select id="lvb-filter-host">` (option `All hosts` plus each host seen). Re-render when new events arrive (room text of a badge row may change when the door crossing arrives).

### Steps
1. Helpers + tests. 2. Render. 3. Manual check in sim mode.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes. Tests: `logSays` for the 6 types above with exact strings (e.g. `auth.login` with `source_ip "192.168.43.23"`, user `ana`, decision `deny` → `Login ana from .23 (deny)`); `roomSays` for `{zone:"desk",body:false,sensing:"ok"}` → `Desk: EMPTY`, `{...body:true}` → `Desk: person`, `sensing:"blinded"` → `Sensing blinded`; `checkMark` for the three cases.
- [ ] Inject → show (sim mode, desk empty): `py tools\inject.py auth.attempt --data "{\"user\":\"ana\",\"source_ip\":\"192.168.43.23\",\"kind\":\"web\",\"password_ok\":true}"` → `#lvb-body` first row: `.lvb-log` = `Login attempt ana from .23`, `.lvb-room` = `Desk: EMPTY`, `.lvb-check` text starts with `—`.
- [ ] `py tools\inject.py zone.enter --zone desk`, then the same attempt → `.lvb-room` = `Desk: person`, `.lvb-check` starts with `✓`, row class `check-ok`.
- [ ] A `zone.enter` event does NOT create a row.
- [ ] Click `#tab-logsvsbody` → `#panel-logsvsbody` visible, `#panel-timeline` hidden; `#tab-timeline` reverses it.
- [ ] `node --check dashboard/js/logsvsbody.js` exits 0.

### How to test without hardware
Sim mode + inject.

### Out of scope
Red rows linked to alerts (B2.13).

### Gotchas
- Four columns only; readable at 4 m: font >= 22 px, colour AND symbol.
- Body-check data comes from the backend (B1.10); the dashboard never computes it.

### If blocked
`body_check` missing on events (B1.10 not merged): rows show `—`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.13 · Highlight suspicious rows
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** B2.12 · **Blocks:** B2.14
**Covers (old IDs):** B2.13
**Read first:** role B B2.13 and the mark table (✓ green, ✗ red, ⚠ amber, — grey)

### Goal
Rows the room disagrees with turn red and name the alert they are evidence for.

### Files
- Modify: `dashboard/js/logic.js`, `dashboard/tests/logic.test.mjs`, `dashboard/js/logsvsbody.js`, `dashboard/style.css`

### Interface (exact)
`logic.js` adds `buildEvidenceMap(events)` → `Map<eventId, {alertId, alertType}>`: for each event whose `type` starts with `alert.`, every id in its `related` maps to `{alertId: ev.id, alertType: ev.type}` (a later alert overwrites an earlier one). `checkMark` gets the first rule: `evidence.has(ev.id)` → `{kind:"bad", mark:"✗", label: alertType without the "alert." prefix, alertId, alertType}`; precedence: bad, then warn, then ok, then na. The map is rebuilt (or incrementally updated) whenever an event arrives and rows are re-rendered, so a row turns red when the alert arrives after it. Red rows get class `check-bad`, attribute `data-alert-id="<alertId>"` and `data-alert-type="<alertType>"`, and the `.lvb-check` cell text `✗ <label>` (e.g. `✗ login_no_body`).
CSS: `check-ok` green `#2ecc71`, `check-bad` red `#ff5252` (row background tinted), `check-warn` amber `#ffab40`, `check-na` grey `#90a4ae`.

### Steps
1. Add map + rule + tests. 2. Render. 3. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes. Tests: `buildEvidenceMap` with an alert `related:["e_a"]` maps `e_a`; precedence: an event that is evidence AND has `body:true` is `bad`; blinded sensing without evidence is `warn`.
- [ ] Inject → show (sim): inject the attempt (as in B2.12, note its id `e_X` from the inject output), then `py tools\inject.py alert.login_no_body --severity high --related e_X --data "{\"explanation\":\"Ana's password was used while nobody was at her desk.\",\"response\":\"login denied\",\"csf\":[\"PR.AA-03\",\"DE.CM-03\",\"DE.AE-03\"]}"` → the attempt row gets class `check-bad`, `data-alert-type="alert.login_no_body"`, `.lvb-check` text `✗ login_no_body`; the earlier `Desk: EMPTY` text stays.
- [ ] `#lvb-filter-suspicious` click → only that row remains; `#lvb-filter-all` restores the others.
- [ ] After `py tools\inject.py --scenario blind --wait` then a new `auth.attempt` → its row class is `check-warn`, `.lvb-room` = `Sensing blinded`, `.lvb-check` starts with `⚠`.

### How to test without hardware
Sim mode + inject.

### Out of scope
Clicking the row (B2.14).

### Gotchas
- Red must also carry the symbol and the alert name (never colour alone).
- Evidence arrives AFTER the row: re-render, don't compute once.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B5.1 · Preflight backend: `GET /api/preflight`
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** B1.5, B1.6 · **Blocks:** B5.2
**Covers (old IDs):** B5 (section "Preflight", the backend half; no old ID)
**Read first:** role B §B-5; contract §12.1 (`GET /api/preflight`), §21 risk 3, §22

### Goal
One endpoint answers "is the stage setup ready?" with green/red and a reason per check.

### Files
- Create: `backend/bvl/core/preflight.py`, `backend/tests/test_preflight.py`
- Modify: `backend/bvl/core/api.py`

### Interface (exact)
`GET /api/preflight[?test_lock=1]` (no token; but `test_lock=1` sends a real `lock`, so it requires the token: 401 without it) → `{"checks": [{"name": str, "ok": bool, "detail": str}, ...]}`. `async def run_preflight(rt, test_lock: bool = False) -> list[dict]`. Check names (exactly these, in this order; `agent_lock_roundtrip` only when `test_lock`):
| name | ok when | detail example |
|---|---|---|
| `backend` | always | `up, mode=live` |
| `token` | `rt.token` not starting with `REPLACE_` and `len(token) >= 16` | `token set` / `token is the example value` |
| `nodes_online` | `state.nodes` has `len(room_cfg["nodes"])` entries all `online` (B5.3) | `4/4 online` |
| `channel` | if every node entry has key `channel`: all equal `room_cfg["sensing"]["channel"]`; if no node reports a channel: ok with detail `not reported by nodes` | `all on 11` |
| `firmware_same` | all node `fw` values equal; `channel` and `firmware_same` skip `kind: ext` nodes (B5.3) | `fw 0.3.1` |
| `link_rates` | every link of `room_cfg["links"]` has `rate_hz >= 20`, or `>= 1` if one end is a `kind: ext` node (B5.3) | `5/5 links ok (>= 20 Hz, ext >= 1 Hz)` / `low: 0-1 0.5 Hz (...)` |
| `calibration_fresh` | `calibration.empty_at` not null and `now - empty_at < 900` | `calibrated 4 min ago` |
| `agent_connected` | every host in `hosts_cfg["hosts"]` that has a `zone` has `state.agents[host].connected` | `DESK-01 connected` |
| `agent_lock_roundtrip` | `hub.send_command(host,"lock")` gets a `response.lock` with `ok` within 6 s | `lock ok in 0.4 s` |
| `portal` | `httpx.get("http://<soc_ip>:8100/", timeout=1.0)` returns any HTTP status (`soc_ip` from `hosts_cfg`, default `127.0.0.1`) | `portal HTTP 200` |
| `hosts_ping` | every host with an `ip` answers one ping (Windows `ping -n 1 -w 1000 <ip>`, else `ping -c 1 -W 1 <ip>`; run via `asyncio.to_thread`) | `DESK-01 .21 ok` |
| `mode_live` | `state.mode == "live"` | `mode=sim` |
| `disk_space` | free space of `data/` >= 1 GB (`shutil.disk_usage`) | `42 GB free` |
| `clock` | current year >= 2025 | ISO time |
| `no_isolated` | no agent has `isolated == True` | `none isolated` |
Checks never raise: an exception becomes `ok:false, detail:"error: <msg>"`.
```
curl -s $BASE/api/preflight
# -> {"checks":[{"name":"backend","ok":true,"detail":"up, mode=live"}, ...]}
curl -s -H "Authorization: Bearer $BVL_TOKEN" "$BASE/api/preflight?test_lock=1"   # locks DESK-01's screen!
```

### Steps
1. Implement `preflight.py` + route. 2. Tests with a built `rt`: fresh sim/no nodes → `nodes_online` false, `mode_live` false; set state via `state.set_sensing_fragment({...4 online nodes, links with rate_hz 48, calibration empty_at=now-60...})` → those turn ok; token `REPLACE_WITH_32_HEX_CHARS` → `token` false; agent connected via `state.set_agent("DESK-01", connected=True)`; `no_isolated` false when `isolated=True`; `test_lock=1` without a token → 401.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_preflight.py -q` → all pass.
- [ ] `curl -s $BASE/api/preflight` returns the check names in the table's order.
- [ ] `pytest` passes.

### How to test without hardware
Fake the state in tests; `ping` and `portal` use localhost in tests (monkeypatch `httpx.get` and the ping runner).

### HUMAN steps
Full green needs real nodes and DESK-01 (T7).

### Out of scope
The PowerShell wrapper and the HTML page (B5.2).

### Gotchas
- `channel` per node is in contract §14 (A3.6a fills it from `HB`); before A3.6a lands, or while it is `null`, the check passes with "not reported".
- The `test_lock` option really locks the screen: never run it automatically.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B5.2 · `tools/preflight.ps1` + `dashboard/preflight.html`
**Role:** B (Platform) · **Priority:** must · **Size:** M · **Milestone:** C3 · **Hardware:** yes (Windows run)
**Depends on:** B5.1 · **Blocks:** T6, T7
**Covers (old IDs):** B5 (preflight script + page)
**Read first:** role B §B-5 items 5-6 (`Test-NetConnection`); contract §21 risk 3

### Goal
Before each rehearsal the operator runs one script (or opens one page) and sees every check green or red with the reason.

### Files
- Create: `tools/preflight.ps1`, `dashboard/preflight.html`, `dashboard/js/preflight.js`
- Modify: none (the top-bar link `#link-preflight` already exists from B2.1; set its `href="preflight.html"` in `index.html`)

### Interface (exact)
`tools/preflight.ps1 [-BaseUrl http://localhost:8000] [-TestLock]`:
1. `Invoke-RestMethod "$BaseUrl/api/preflight"` (with `-TestLock`: add `?test_lock=1` and the header `Authorization: Bearer <token from .env>`); print one line per check: `[ OK ] <name> - <detail>` (green) or `[FAIL] <name> - <detail>` (red).
2. Local checks: read `soc_ip` from `config\hosts.yaml` with regex `(?m)^soc_ip:\s*(\S+)`; `Test-NetConnection <soc_ip> -Port 8000` and `-Port 8100` (print `[ OK ] port 8000 open` / `[FAIL] port 8100 closed`); `Test-Connection -Count 1` to every `ip:` found in `hosts.yaml`.
3. Last line `PREFLIGHT PASSED` (exit 0) or `PREFLIGHT FAILED: <n> checks red` (exit 1).
`dashboard/preflight.html` (module `js/preflight.js`): table with one row per check `<tr id="pf-<name>" class="pf-ok|pf-fail">`; button `#pf-run` (fetches `/api/preflight`); checkbox `#pf-test-lock` ("also test lock: locks DESK-01's screen") that adds `?test_lock=1` with the token; summary `#pf-summary` = `ALL GREEN` or `<n> RED`. Large fonts, colour + word `OK`/`FAIL`.

### Steps
1. Write the page and script. 2. Syntax-check the script.

### Acceptance criteria (all must pass)
- [ ] `node --check dashboard/js/preflight.js` exits 0; `python tools/ci/check_dashboard.py` passes (no external links).
- [ ] Inject → show: open `http://localhost:8000/preflight.html`, click `#pf-run` → rows `#pf-backend` (class `pf-ok`) and `#pf-token` appear; `#pf-nodes_online` has class `pf-fail` in sim mode and `#pf-summary` shows `<n> RED`.
- [ ] `pwsh -NoProfile -Command "[void][System.Management.Automation.Language.Parser]::ParseFile('tools/preflight.ps1',[ref]\$null,[ref]\$e); if(\$e){exit 1}"` exits 0 when `pwsh` is installed (else the Windows run below).

### How to test without hardware
The page against the backend; the script parse check.

### HUMAN steps
On the SOC laptop: `powershell -ExecutionPolicy Bypass -File tools\preflight.ps1`; expected: failing lines name exactly what to fix. Run it with `-TestLock` only when DESK-01 is in front of you.

### Out of scope
Fixing the failures (owners).

### Gotchas
- PowerShell scripts need `-ExecutionPolicy Bypass` on a fresh laptop.
- Never print the token.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B5.3 · Preflight + dashboard for ext transmitter nodes
**Role:** B (Platform) · **Priority:** must · **Size:** S · **Milestone:** C3
**Depends on:** B5.2 (merged), A1.14 (#347) (`nodes[n].kind`) · **Blocks:** T6, T7 (preflight green)
**Covers (old IDs):** none (new)
**Read first:** contract §14; `backend/bvl/core/preflight.py`; A1.14

### Goal
Preflight can turn green on the 2-board layout. Two nodes are a phone and a laptop (`kind: "ext"`): they report no `fw` or `channel`, and their links run at about 1 to 7 lines/s (laptop to C6 about 7, phone to C6 about 6, laptop to CAM about 4, phone to CAM about 1 to 3). The ESP-NOW link `0-3` runs at about 30 to 40 lines/s per direction (measured in #345), not 50, so the old "every link >= 30 Hz" check would sometimes fail it.

### Files
- Modify: `backend/bvl/core/preflight.py`, its tests, `dashboard/js/map.js` (node label), `dashboard/js/logic.js` if the node count text needs it
- Do NOT touch: `sensing.*` (A)

### Interface (exact)
- `_nodes_online`: pass when every node in `snap["nodes"]` is online and their count equals `len(room.yaml nodes)` (no hard-coded 4).
- `_channel` and `_firmware_same`: only nodes whose `kind` is not `"ext"`.
- `_link_rates`: a link with an ext node at one end needs >= 1 Hz, other links (ESP-NOW, `0-3`) need >= 20 Hz (not 30: the measured rate is 30 to 40 and drops to about 20 with `RATE 20` on the C6); the message names the failing links.
- `_nodes_online` count text: "4/4" comes from `len(nodes)`, not a constant.
- Map: ext nodes are drawn with their `room.yaml` `name` (e.g. "NE laptop", "SE phone") instead of only `N1`/`N2`.

### Steps
1. Change the checks and the tests (fake snapshot with 2 ESP32 + 2 ext nodes: all green; ext link at 0.5 Hz: red with the link named; ESP-NOW link at 25 Hz: green; at 15 Hz: red).
2. Map label.

### Acceptance criteria (all must pass)
- [ ] `pytest` (whole repo) passes; dashboard Node tests pass.
- [ ] A snapshot with 2 ESP32 + 2 ext nodes, all online, ESP-NOW link 35 Hz and ext links 1.5 to 7 Hz passes `_nodes_online`, `_channel`, `_firmware_same`, `_link_rates`.

### How to test without hardware
Fake snapshots in the tests.

### HUMAN steps (if any)
none (T6 runs preflight live).

### Out of scope
Sensing engine (A1.14).

### Gotchas
Snapshots from before A1.14 have no `kind`: treat a missing `kind` as `"esp32"`.

### If blocked
Accept the red rows by name at T7 (the card allows "red items named and accepted").

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/B5.3`, branch `<issue#>-B5.3-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.5 · CI job `scenarios`: sim scenarios 1-5
**Role:** B (Platform) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** B1.9b, B6.1 · **Blocks:** B6.12
**Covers (old IDs):** B6.5
**Read first:** role B §B6.5; contract §20 (expected alerts per scenario)

### Goal
CI starts the backend in sim mode, runs scenarios 1-5, and asserts the alerts each should produce; this is the C2 gate, automated.

### Files
- Create: `tools/ci/run_scenarios.py`, `tools/tests/test_run_scenarios.py`
- Modify: `.github/workflows/ci.yml` (job), `tools/check.sh`, `tools/check.ps1` (append the same command)

### Interface (exact)
`tools/ci/run_scenarios.py [--base http://127.0.0.1:8000] [--token <tok>]` (token from env `BVL_TOKEN` by default): waits up to 20 s for `GET /api/health`; `POST /api/control/mode {"mode":"sim"}`; for each scenario in this order runs `POST /api/sim/scenario`, sleeps `duration_s + 1.5`, then reads `GET /api/events?since=<start_ts>&limit=1000` and checks:
| scenario | must contain (types) | must NOT contain |
|---|---|---|
| `normal` | `auth.login` with `data.decision == "allow"` | any `alert.*` |
| `tailgate` | `alert.tailgate` | - |
| `empty_room` | `alert.login_no_body`, `auth.login` with `data.decision == "deny"` | - |
| `ghost_usb` | `alert.ghost`, `alert.usb_intrusion` | - |
| `blind` | `alert.sensing_blinded` | - |
(`response.lock` is not asserted: no agent in CI.) Prints `OK <scenario>` or `FAIL <scenario>: missing <type>` per scenario; exit 1 on any failure; rules that are not loaded produce `SKIP <scenario>: rule <name> not loaded` instead of FAIL.
Job (append under `jobs:`):
```yaml
  scenarios:
    name: scenarios
    runs-on: ubuntu-latest
    timeout-minutes: 10
    env:
      BVL_TOKEN: ci-token-0123456789abcdef
      BVL_SALT: ci-salt-0123456789abcdef
      BVL_START_MODE: sim
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: backend/requirements.txt
      - run: pip install -r backend/requirements.txt
      - run: |
          python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000 > backend.log 2>&1 &
      - run: python tools/ci/run_scenarios.py
      - if: failure()
        run: cat backend.log
```
(the `.env` file does not exist in CI: `create_app` reads `BVL_TOKEN` from the environment.)

### Steps
1. Add the field `rules_loaded` (list of loaded rule names, from `bvl.rules.RULES`) to the `GET /api/health` response. The script reads it to decide SKIP vs FAIL. 2. Write the script; unit-test its assertion logic with canned event lists (a function `check_scenario(name, events) -> list[str]` returning missing items). 3. Add the job + local script lines. 4. Push and read the run.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_run_scenarios.py -q` → pass (cases: normal with an alert → fail; tailgate without alert → fail; all satisfied → empty list).
- [ ] Locally: start the backend with `BVL_START_MODE=sim`, run `python tools/ci/run_scenarios.py` → five lines `OK`/`SKIP`, exit 0 once the rules exist.
- [ ] The `scenarios` job is green on the PR.

### How to test without hardware
CI is the test.

### Out of scope
Exfil/radio scenarios (add later if rules exist), response commands.

### Gotchas
- Scenarios run in sim mode only (`BVL_START_MODE=sim`).
- Cooldowns reset between scenarios via the `reset` step (B1.9b).
- Total time must stay well under 3 min: durations sum to ~25 s.

### If blocked
A rule is not merged: SKIP, never red for a missing owner's rule; tell them.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.6 · `tools/ci/check_contract.py` + job `contract`
**Role:** B (Platform) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** B6.1 · **Blocks:** none
**Covers (old IDs):** B6.6
**Read first:** role B §B6.6; contract §11.2, §24; R6

### Goal
Renaming an event or CSF id on one side without the other fails CI instead of failing silently on stage.

### Files
- Create: `tools/ci/check_contract.py`, `tools/tests/test_check_contract.py`
- Modify: `.github/workflows/ci.yml` (job), `tools/check.sh`, `tools/check.ps1`

### Interface (exact)
`python tools/ci/check_contract.py` (run from the repo root with `PYTHONPATH=backend`) performs three checks and prints `contract OK` or one `FAIL <what>: <detail>` line per problem (exit 1):
1. **Alert types**: collect allowed types = every backticked dotted name inside contract §11.2 (text between the line `### 11.2 Catalogue` and the next `## ` heading of `docs/00-SHARED-CONTRACT.md`, regex `` `([a-z_]+(?:\.[a-z_]+)+)` ``) plus the constant `EXTRA_TYPES = set()` (for a type whose contract PR is still open; empty now that §11.2 lists `auth.verified`, `usb.allowed`, `system.auth_failure`, `system.sensing_restored`). Every string literal matching `["'](alert\.[a-z_]+)["']` in `backend/bvl/rules/*.py` must be in the allowed set.
2. **CSF ids**: every string literal matching `["']((?:GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(?:-\d{2})?)["']` in `backend/bvl/**/*.py` must pass `bvl.csf.check([id])` (if `bvl.csf` cannot be imported: print `SKIP csf: bvl.csf missing` and continue).
3. **Config**: every `config/*.yaml` parses with `yaml.safe_load` and is a mapping.
Job:
```yaml
  contract:
    name: contract
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: backend/requirements.txt
      - run: pip install -r backend/requirements.txt
      - run: PYTHONPATH=backend python tools/ci/check_contract.py
```

### Steps
1. Implement three functions `check_alert_types(root)`, `check_csf_ids(root)`, `check_configs(root)` each returning a list of problem strings; `main` aggregates. 2. Tests with a fake tree in `tmp_path` (a rules file using `"alert.typo"` → problem; a malformed yaml → problem; a clean tree → no problems; `root` is a parameter).

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_check_contract.py -q` → pass.
- [ ] `PYTHONPATH=backend python tools/ci/check_contract.py` prints `contract OK` on `main` (or only `SKIP` lines + OK).
- [ ] Creating `backend/bvl/rules/_tmp.py` with `X = "alert.nonexistent"` makes it exit 1 (verify, then delete).

### How to test without hardware
Local + CI.

### Out of scope
Checking `ctx.emit` non-alert types (can be added later).

### Gotchas
- `auth.verified`, `usb.allowed`, `system.auth_failure` and `system.sensing_restored` are in contract §11.2, so `EXTRA_TYPES` stays empty unless a new type is pending a contract PR.
- `PR.IR`, `RS.CO`, `RC.RP` are category-level ids in contract §24.2: `bvl.csf.check` must accept them (D6.2); if it does not, tell D.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.7 · CI job `secrets` (gitleaks, `.env` not tracked)
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** B6.1 · **Blocks:** none
**Covers (old IDs):** B6.7
**Read first:** role B §B6.7; R4 (public repo), R9

### Goal
A leaked `BVL_TOKEN` or a committed `.env` fails the build before judges can see it.

### Files
- Modify: `.github/workflows/ci.yml`, `tools/check.sh`, `tools/check.ps1` (local step: `git ls-files --error-unmatch .env` must fail)

### Interface (exact)
```yaml
  secrets:
    name: secrets
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: .env must not be tracked
        run: |
          if git ls-files --error-unmatch .env >/dev/null 2>&1; then echo ".env is tracked by git"; exit 1; fi
      - name: gitleaks
        run: |
          curl -sSL -o gitleaks.tgz https://github.com/gitleaks/gitleaks/releases/download/v8.21.2/gitleaks_8.21.2_linux_x64.tar.gz
          tar -xzf gitleaks.tgz gitleaks
          ./gitleaks detect --source . --no-banner --redact --verbose
```
(Verify that release v8.21.2 exists at implementation time; if not, use the newest release and write its version in the PR. This downloads a CLI for scanning only: no publish step, R9.)

### Steps
1. Add the job. 2. Verify green on the PR. 3. Prove it catches something: on a throwaway branch commit a file with a fake AWS-style key (`AKIA` + 16 uppercase letters, clearly fake) and confirm the job turns red; delete the branch (never merge it).

### Acceptance criteria (all must pass)
- [ ] `secrets` job green on a clean PR.
- [ ] Throwaway branch with a tracked `.env` makes the first step red (verify once, do not merge).
- [ ] `git ls-files | grep -c "^.env$"` prints `0` on `main`.

### How to test without hardware
CI.

### Out of scope
Rotating a leaked token (T procedure: regenerate `.env`, redistribute).

### Gotchas
- `.env.example` placeholders must not trigger gitleaks; if they do, add `.gitleaks.toml` with an allowlist for that file only.
- Never put a real-looking secret in a test.

### If blocked
Release download blocked: use `docker run zricethezav/gitleaks`-free alternative `pip install detect-secrets` and tell the team.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.8 · CI job `deps` (pinned versions, `pip-audit`)
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** B6.1 · **Blocks:** none
**Covers (old IDs):** B6.8
**Read first:** role B §B6.8

### Goal
`requirements.txt` has exact pins and no known-vulnerable packages, so "few, pinned dependencies" is true in the pitch.

### Files
- Create: `tools/ci/check_pins.py`, `tools/tests/test_check_pins.py`
- Modify: `backend/requirements.txt` (pin everything), `.github/workflows/ci.yml`, `tools/check.sh`, `tools/check.ps1`

### Interface (exact)
`tools/ci/check_pins.py [file ...]` (default: `backend/requirements.txt`): every line that is not blank and does not start with `#` must match `^[A-Za-z0-9_.\-]+(\[[A-Za-z0-9_,\-]+\])?==[A-Za-z0-9_.\-+!]+$`; prints `FAIL <file>:<line>: <text> is not pinned with ==` per bad line, `pins OK` otherwise; exit 1 on any failure.
Job:
```yaml
  deps:
    name: deps
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python tools/ci/check_pins.py
      - run: pip install pip-audit
      - run: pip-audit -r backend/requirements.txt
```

### Steps
1. In a clean 3.12 venv install the current unpinned `backend/requirements.txt`, then pin each **direct** dependency line to the installed version (`pip show <name>`), e.g. `fastapi==x.y.z`, `uvicorn[standard]==x.y.z`; keep the comment lines of other roles. Tell A, C, D in chat: new lines must be pinned from now on. 2. Add the script, tests (a pinned file passes; `fastapi>=0.100` fails; a comment line is ignored), job.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_check_pins.py -q` → pass.
- [ ] `python tools/ci/check_pins.py` prints `pins OK`.
- [ ] `pip install -r backend/requirements.txt` still works on 3.12 after pinning, and `pytest` passes.
- [ ] `pip-audit -r backend/requirements.txt` exits 0 (if a vulnerability has no fix, add `--ignore-vuln <ID>` with a comment naming the ID in the workflow and mention it in the PR).

### How to test without hardware
Local + CI.

### Out of scope
Hash-pinning, lock files.

### Gotchas
- Windows-only packages (e.g. `psutil`, `pywin32`) pinned in the same file must also install on Linux CI; if a package is Windows-only add an environment marker `; sys_platform == "win32"` (the regex above does not allow markers: extend it to allow `\s*;.*` and keep `==` mandatory).
- `pip-audit` needs network access: expected in CI.

### If blocked
A package cannot be pinned (yanked): pin the previous version and note it in the PR.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.9 · CI job `windows-imports`
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** B6.1 · **Blocks:** none
**Covers (old IDs):** B6.9
**Read first:** role B §B6.9; R3 (modules importable on Linux)

### Goal
Windows-only code (agent, portal, USB monitor, scanner) at least imports on a Windows runner.

### Files
- Create: `tools/ci/check_imports.py`, `tools/tests/test_check_imports.py`
- Modify: `.github/workflows/ci.yml`

### Interface (exact)
`tools/ci/check_imports.py`: `MODULES = ["agent.desk_agent", "agent.modules.usb_monitor", "portal.portal", "radio.ap_scanner"]` (dotted module names; the file path is `<root>/` + name with dots replaced by `/` + `.py`). For each module whose file exists: `importlib.import_module` (with `sys.path` extended by the repo root and `backend/`); print `OK <module>` or `FAIL <module>: <exception>`; missing files print `SKIP <module> (file not present)`; exit 1 on any FAIL. Importing must have no side effects (owners keep `if __name__ == "__main__"` guards, R3).
Job:
```yaml
  windows-imports:
    name: windows-imports
    runs-on: windows-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: backend/requirements.txt
      - run: pip install -r backend/requirements.txt
      - run: python tools/ci/check_imports.py
```
This job is not in the branch-protection required list (slow, 2x minutes on private repos).

### Steps
1. Write the script; test `check_module(name, root)` with a `tmp_path` module that raises on import (FAIL) and a clean one (OK). 2. Add the job.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_check_imports.py -q` → pass.
- [ ] `python tools/ci/check_imports.py` exits 0 locally (all SKIP or OK).
- [ ] The `windows-imports` job is green on the PR.

### How to test without hardware
CI Windows runner.

### Out of scope
Running the agent, elevation, real Windows APIs.

### Gotchas
- A module that touches `ctypes.windll` at import time fails on Linux and breaks R3: tell the owner to move it inside a function.
- Module names must match the owners' real files; update `MODULES` if C/D name files differently (check `docs/tasks/C-tasks.md`, `D-tasks.md`).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.7 · Door animation + occupancy counter
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** B2.3 · **Blocks:** none
**Covers (old IDs):** B2.7
**Read first:** role B §B2.7

### Goal
Door crossings are visible from the back of the room: an arrow animates for 1.5 s and the occupancy number pulses.

### Files
- Create: `dashboard/js/door.js`
- Modify: `dashboard/js/logic.js` (+ `isFreshDoorEvent`), `dashboard/tests/logic.test.mjs`, `dashboard/app.js`, `dashboard/style.css`; the SVG element is added by `door.js` inside `#floor-map`

### Interface (exact)
`logic.js`: `isFreshDoorEvent(ev, nowSec)` → `ev.type === "door.cross" && nowSec - ev.ts <= 5` (so history loaded on page open does not animate). `door.js` exports `initDoor()`: on a fresh `door.cross` event, shows `<g id="door-arrow">` near `#door-marker` with attribute `data-direction="in"` (arrow pointing into the room, text "IN") or `"out"` (text "OUT"), visible 1.5 s, then `hidden`; also adds class `pulse` to `#occupancy` for 1.5 s. Respect `prefers-reduced-motion` (no animation, still shows the arrow).

### Steps
1. Implement + test `isFreshDoorEvent`. 2. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes; `node --check dashboard/js/door.js` exits 0.
- [ ] Inject → show: `py tools\inject.py door.cross --data "{\"direction\":\"in\",\"occupancy_after\":1}"` → `#door-arrow` exists with `data-direction="in"` and is visible; 1.5 s later it is `hidden`; `#occupancy` has class `pulse` meanwhile.
- [ ] Same with `"out"` → `data-direction="out"`.
- [ ] Reloading the page does NOT animate old door events.

### How to test without hardware
Sim + inject.

### Out of scope
Sound (B2.10).

### Gotchas
- Never rely on animation alone: the timeline row and counter carry the same information.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.8 · CSF strip
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B2.1, B1.7b · **Blocks:** none
**Covers (old IDs):** B2.8
**Read first:** contract §24.1, §24.3; role B §B2.8

### Goal
Six tiles GV ID PR DE RS RC pulse when an event with `data.csf` arrives; hover (and clicking an alert-card chip) shows the official titles.

### Files
- Create: `dashboard/js/csf.js`
- Modify: `dashboard/js/logic.js` (+ `functionsOf`), `dashboard/tests/logic.test.mjs`, `dashboard/js/alertcard.js` (make `.csf-chip` clickable), `dashboard/app.js`, `dashboard/style.css`

### Interface (exact)
`logic.js`: `functionsOf(csfIds)` → sorted unique list of Function prefixes (`"DE.CM-02"` → `"DE"`; `"PR.IR"` → `"PR"`). `csf.js` exports `initCsfStrip()`, `csfTitle(id)`: loads `GET /api/csf` once (`{functions, categories, subcategories}`; failure → empty maps). For every event with `data.csf` (any type), each tile `#csf-<FN>` gets class `pulse` for 2 s and keeps a counter `data-count`. Tile hover (`title` attribute): `<Function name>: <ids seen> ...`; each id is followed by its official title from `subcategories`, or from `categories` for category-level ids like `PR.IR` (contract §24.2), if known. Clicking a `.csf-chip` (alert card) or a tile opens `#csf-popover` (new element, absolutely positioned) listing `<id>: <official title>`; click elsewhere closes it. Tiles show the function name in text (`DE`), not colour only.

### Steps
1. Implement. 2. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --test dashboard/tests` passes (`functionsOf(["DE.CM-02","DE.AE-03","PR.IR"])` equals `["DE","PR"]`); `node --check dashboard/js/csf.js` exits 0.
- [ ] Inject → show: the alert from B2.4's example (`alert.ghost` with csf `PR.AA-06`, `DE.CM-02`, `DE.AE-03`) → `#csf-PR` and `#csf-DE` get class `pulse`; `#csf-GV` does not; 2 s later `pulse` is gone and `#csf-DE` has `data-count="1"`.
- [ ] Click a `.csf-chip[data-csf="DE.CM-02"]` → `#csf-popover` visible and text contains `DE.CM-02`.
- [ ] `curl -s $BASE/api/csf` returns `functions` with the six names.

### How to test without hardware
Inject.

### Out of scope
The coverage page (D).

### Gotchas
- Titles come from D's verified `bvl/csf.py`; do not hard-code official titles in JS.

### If blocked
`/api/csf` empty: tiles still pulse, popover shows ids only.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B3.1 · Incident report (`GET /api/report/{alert_id}`) + alert-card button
**Role:** B (Platform) · **Priority:** should · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B1.5, B2.4 · **Blocks:** B2.14, B2.11
**Covers (old IDs):** B-3 (Incident report; no old ID)
**Read first:** role B §B-3; contract §24.2 (incident report: `RS.AN-03`, `RS.CO`), §24.3

### Goal
One click turns an alert into a printable report: Detect (evidence) → Respond → Recover, with CSF ids and titles.

### Files
- Create: `backend/bvl/core/report.py`, `backend/tests/test_report.py`
- Modify: `backend/bvl/core/api.py`, `dashboard/js/alertcard.js`, `dashboard/index.html`

### Interface (exact)
```python
def build_report(rt, alert_id: str) -> dict | None     # None if unknown or not an alert.*
def render_md(report: dict) -> str
def render_html(report: dict) -> str                    # self-contained page, @media print CSS, html.escape on all values
```
Report dict keys: `alert` (the event), `summary` (one line: `<type> (<severity>) at <HH:MM:SS> in room "<room name or Demo Lab>"`), `detect` (the alert's `related` events found on the bus plus the alert itself, ordered by `ts`), `respond` (all `response.*` events with `abs(ts - alert.ts) <= 60` and (`host == alert.host` if the alert has a host, else `zone == alert.zone` if it has a zone, else any)), `recover` (events of type `response.release` or `sensing.calibrated` with `ts > alert.ts` and `ts <= alert.ts + 600` under the same host/zone rule), `csf` (list of `{id, title}` for `alert.data.csf` plus every `data.csf` of respond/recover events, titles from `bvl.csf.SUBCATEGORIES.get(id, "")`), `generated_at`.
Routes (no token, read-only):
```
GET /api/report/<alert_id>              -> text/html (printable page)
GET /api/report/<alert_id>?format=md    -> text/markdown
```
404 `{"detail":"alert not found"}` for unknown ids. Markdown/HTML sections in this order with these headings: `# Incident report: <alert title>`, `## Summary`, `## Detect`, `## Respond`, `## Recover`, `## NIST CSF 2.0`, footer line `Generated automatically by Body-vs-Logs.` Each event line: `HH:MM:SS  <type>  <title>`.
Dashboard: `#alert-card` gets `<a id="alert-report-link" target="_blank">Incident report</a>` with `href="/api/report/<alert id>"` (`rel="noopener"`), visible when an alert is shown; `#link-report` in the top bar points to the same report of the latest alert.

### Steps
1. Implement build/render. 2. Routes. 3. Button. 4. Tests: build a bus with a swipe, door events, an `alert.tailgate` listing them in `related`, a `response.lock` 5 s later and a `response.release` 30 s later → `detect` has the 3 evidence events in order, `respond`/`recover` contain the right events, an unrelated `response.lock` on another host is excluded, HTML escapes `<script>` in a title, `?format=md` starts with `# Incident report:`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_report.py -q` → all pass.
- [ ] Inject → show: `py tools\inject.py --scenario tailgate --wait` (sim, rules merged) then `curl -s "$BASE/api/report/<alert id>?format=md"` prints the headings above and the evidence; `#alert-report-link` has the same href.
- [ ] `curl -s -o /dev/null -w "%{http_code}" $BASE/api/report/e_000000000000` prints `404`.
- [ ] `node --check dashboard/js/alertcard.js` exits 0; `pytest` passes.

### How to test without hardware
Sim scenario or injected alert with `--related`.

### Out of scope
PDF export; per-incident storage on disk.

### Gotchas
- Escape every value in HTML (events contain user-controlled text such as USB labels).
- CSF tags for the report itself: `RS.AN-03`, `RS.CO` (contract §24.2); mention them in the footer.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.14 · Click a red row: open its alert card and report
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B2.13, B2.4, B3.1 · **Blocks:** none
**Covers (old IDs):** B2.14
**Read first:** role B B2.14

### Goal
Clicking a contradicted row jumps to the alert it is evidence for.

### Files
- Modify: `dashboard/js/logsvsbody.js`, `dashboard/js/alertcard.js`, `dashboard/style.css`

### Interface (exact)
Clicking a `tr.check-bad` row calls `showAlert(alertId)` (new export of `alertcard.js`): the card shows that alert even if it is not the newest (`#alert-card[data-alert-id]` = that id) and a small link `#lvb-open-report` appears in the clicked row's check cell pointing to `/api/report/<alertId>`. Clicking elsewhere on the card's "back" link `#alert-latest` (new) returns to the newest alert.

### Steps
1. Implement. 2. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --check` on the two files exits 0.
- [ ] Inject → show: create two alerts (B2.13's `alert.login_no_body` first, then the B2.4 `alert.ghost`), click the red Logs-vs-Body row → `#alert-card` `data-alert-id` equals the `login_no_body` alert id and `#alert-title` shows its title; click `#alert-latest` → back to the ghost alert.
- [ ] `#lvb-open-report` href ends with `/api/report/<that alert id>`.

### How to test without hardware
Sim + inject.

### Out of scope
Everything else.

### Gotchas
- Rows without evidence are not clickable.

### If blocked
B3.1 not merged: omit the report link.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.11 · Links to `sensing.html` and the incident report
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B2.5, B3.1 · **Blocks:** none
**Covers (old IDs):** B2.11
**Read first:** role B B2.11; role A §A-5

### Goal
Top-bar links open A's sensing debug page and the latest incident report.

### Files
- Modify: `dashboard/index.html`, `dashboard/js/topbar.js`

### Interface (exact)
`#link-sensing` → `href="sensing.html"` text "Sensing view"; `#link-preflight` → `href="preflight.html"`; `#link-report` text "Incident report": `href` set to `/api/report/<id of the latest alert.* event>`, hidden (`hidden`) when no alert exists. All open in a new tab (`target="_blank" rel="noopener"`).

### Steps
1. Implement. 2. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --check dashboard/js/topbar.js` exits 0; `python tools/ci/check_dashboard.py` passes.
- [ ] `document.querySelector('#link-sensing').getAttribute('href') === 'sensing.html'`; with no alerts `#link-report` is hidden; after injecting the B2.4 alert it is visible and its href ends with that alert's id.

### How to test without hardware
Inject.

### Out of scope
A's page itself (A5.x).

### Gotchas
- Relative hrefs only (no external URLs: B6.3).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B4.3 · `start_soc.ps1`
**Role:** B (Platform) · **Priority:** should · **Size:** S · **Milestone:** SUN10 · **Hardware:** yes (Windows run)
**Depends on:** B4.2 · **Blocks:** T7
**Covers (old IDs):** B4.3
**Read first:** role B §B4.3; README run table (B4.2)

### Goal
One command on the SOC laptop opens backend (:8000), portal (:8100) and AP scanner in separate windows.

### Files
- Create: `start_soc.ps1` (repo root)

### Interface (exact)
`start_soc.ps1 [-NoScanner]`: `Set-Location $PSScriptRoot`; checks `.venv\Scripts\python.exe` and `.env` exist (else prints what is missing and exits 1); then `Start-Process powershell -ArgumentList '-NoExit','-Command', '<command>'` three times with the commands from the README table: backend `.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000`, portal `.venv\Scripts\python.exe -m uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100` (use C's real command from `docs/tasks/C-tasks.md` if it differs), scanner `.venv\Scripts\python.exe radio\ap_scanner.py` (skipped with `-NoScanner`). Prints the dashboard URL `http://<soc_ip>:8000/` (from `config\hosts.yaml`).

### Steps
1. Write the script. 2. Parse check.

### Acceptance criteria (all must pass)
- [ ] `pwsh -NoProfile -Command "[void][System.Management.Automation.Language.Parser]::ParseFile('start_soc.ps1',[ref]\$null,[ref]\$e); if(\$e){exit 1}"` exits 0 when `pwsh` exists.
- [ ] The script starts no process without `.venv` present (prints `missing .venv` and exits 1).

### How to test without hardware
Parse check only.

### HUMAN steps
On the SOC laptop: run it; three windows open; `http://localhost:8000/api/health` answers.

### Out of scope
Agent on DESK-01 (C), starting anything on other laptops.

### Gotchas
- Does not elevate; the agent (DESK-01) is the only elevated process.

### If blocked
Portal not ready: run with only the backend (comment-out via a `-NoPortal` switch).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B2.10 · Sound on critical alerts
**Role:** B (Platform) · **Priority:** stretch · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B2.5 · **Blocks:** none
**Covers (old IDs):** B2.10
**Read first:** role B B2.10

### Goal
A short tone on each new `critical` alert, with an on/off toggle in the top bar.

### Files
- Create: `dashboard/js/sound.js`; Modify: `dashboard/index.html`, `dashboard/app.js`

### Interface (exact)
`#sound-toggle` (checkbox + label "Sound", default off; browsers need a user click before audio). `sound.js` exports `initSound()`: on a fresh (ts within 5 s) event with `severity === "critical"` and the toggle on, play a 0.4 s 880 Hz tone with the Web Audio API (`OscillatorNode`, no audio files). `window.__lastBeep` (number of beeps) increments per tone (for testing).

### Steps
1. Implement. 2. Manual check.

### Acceptance criteria (all must pass)
- [ ] `node --check dashboard/js/sound.js` exits 0.
- [ ] Inject → show: toggle on, inject an alert with `--severity critical` (fields as in B2.4) → `window.__lastBeep === 1`; with the toggle off it stays unchanged; a `high` alert does not beep.

### How to test without hardware
Inject.

### Out of scope
Anything else.

### Gotchas
- No external audio files.

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B1.8b · Hash-chained audit log + `GET /api/audit/verify` + dashboard indicator
**Role:** B (Platform) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B1.8, B2.5 · **Blocks:** none
**Covers (old IDs):** B1.8 (stretch part)
**Read first:** role B §B1.8 stretch; contract §17

### Goal
The event log is tamper-evident (CSF PR.PS-04) and the dashboard shows "Audit log integrity".

### Files
- Modify: `backend/bvl/core/recorder.py`, `backend/bvl/core/api.py`, `backend/app.py` (create `Recorder(..., chain=True)`), `dashboard/js/topbar.js`, `backend/tests/test_recorder.py`

### Interface (exact)
With `chain=True` each line is the event dict plus two keys `prev_hash` and `hash`: `hash = sha256((prev_hash + canonical_json(event)).encode("utf-8")).hexdigest()` where `canonical_json(event) = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` computed on the event WITHOUT `prev_hash`/`hash`; the first line of a file has `prev_hash = "0"*64`; after a restart the chain continues from the last line's `hash` (read the last line at start). `def verify_file(path: Path) -> dict` → `{"ok": bool, "checked": int, "first_bad_line": int | None}` (lines numbered from 1).
```
curl -s $BASE/api/audit/verify      # -> {"ok":true,"checked":42,"first_bad_line":null,"file":"events-20261205.jsonl"}
```
Route (no token) verifies today's file. Dashboard `#audit-status` text `Audit log integrity ✓` (green) when `ok`, `Audit log TAMPERED ✗` (red) otherwise; polled every 30 s.

### Steps
1. Implement chain + verify. 2. Tests: write 5 events, `verify_file` ok; edit line 3's `title` in the file → `first_bad_line == 3`; restart a `Recorder` on the same dir and write one more → still verifies; non-chain files are unaffected.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_recorder.py -q` → all pass including the tamper test.
- [ ] Live: edit one character in `data/events-*.jsonl`, `curl -s $BASE/api/audit/verify` shows `"ok":false` and `#audit-status` shows `TAMPERED`.
- [ ] `node --check dashboard/js/topbar.js` exits 0.

### How to test without hardware
pytest + file edit.

### Out of scope
Signing, remote anchoring.

### Gotchas
- Flush before verifying the live file (verify calls `recorder.flush()` first).
- `/api/events` output must not expose `prev_hash`/`hash` (the ring holds plain events; only the file lines carry them).

### If blocked
none.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.10 · Firmware build workflow (`firmware.yml`)
**Role:** B (Platform) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B6.1 · **Blocks:** none
**Covers (old IDs):** B6.10
**Read first:** role B §B6.10; contract §8 (ESP-IDF 5.3/5.4)

### Goal
A compile error in A's or D's firmware fails CI, but only when `firmware/**` changes. Build only, no flashing, no release (R9).

### Files
- Create: `.github/workflows/firmware.yml`

### Interface (exact)
```yaml
name: Firmware build
on:
  push:
    paths: ["firmware/**", ".github/workflows/firmware.yml"]
  pull_request:
    paths: ["firmware/**", ".github/workflows/firmware.yml"]
permissions:
  contents: read
concurrency:
  group: firmware-${{ github.ref }}
  cancel-in-progress: true
jobs:
  build:
    name: firmware-build
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - uses: espressif/esp-idf-ci-action@v1
        with:
          esp_idf_version: v5.4
          target: esp32
          path: firmware
```
Use the chip chosen in A0.1 for `target` (e.g. `esp32s3`) and the ESP-IDF version A installed (5.3 or 5.4). Verify the action inputs against the action's README before merging.

### Steps
1. Create the file. 2. Open a PR touching a file under `firmware/` and watch the run.

### Acceptance criteria (all must pass)
- [ ] `python -c "import yaml;d=yaml.safe_load(open('.github/workflows/firmware.yml'));assert d['permissions']=={'contents':'read'}"` exits 0.
- [ ] A PR that touches only `README.md` does NOT trigger the workflow; one touching `firmware/**` does and the build is green when A's firmware compiles.
- [ ] `grep -ciE "deploy|publish|release|upload-artifact" .github/workflows/firmware.yml` prints `0`.

### How to test without hardware
GitHub Actions.

### Out of scope
Flashing (HUMAN, A).

### Gotchas
- Large job (~5-10 min), kept out of the main workflow so the 3 min budget holds.

### If blocked
Firmware does not build in CI but builds locally: stretch item, drop it (do not block PRs; do not add it to the required checks).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.11 · Replay regression (`tools/ci/replay_regression.py`)
**Role:** B (Platform) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B6.1, A's CI fixture `backend/tests/fixtures/replay/` (A6.3) + `tools/replay.py` (A6.2) · **Blocks:** none
**Covers (old IDs):** B6.11
**Read first:** role B §B6.11; role A §A6 (recordings, `tools/replay.py`)

### Goal
A sensing tweak that breaks a scenario that worked yesterday turns CI red.

### Files
- Create: `tools/ci/replay_regression.py`, `tools/tests/test_replay_regression.py`
- Modify: `.github/workflows/ci.yml` (job `replay`)

### Interface (exact)
`python tools/ci/replay_regression.py [--update] [--dir backend/tests/fixtures/replay] [--base http://127.0.0.1:8000]`: for each `<dir>/<name>.jsonl` that has a sibling `<dir>/<name>.expected.json` (default dir = the committed CI fixture folder; `recordings/` is not in git, contract §7, but `--dir recordings` works locally): start from a backend in live mode with no serial ports (CI), run A's `python tools/replay.py <dir>/<name>.jsonl --speed 10` (flags per A's A6.2 card; adjust here if A's CLI differs), read `GET /api/events?since=<start>&limit=1000`, extract the ordered list `[{"type","zone","direction"}]` of events whose type is `zone.enter`, `zone.exit` or `door.cross` (`zone` from `ev.zone`, `direction` from `ev.data.direction` or null) and compare to the expected file (exact equality). `--update` writes the expected file instead (HUMAN decision, run after a recording is accepted). Prints `OK <name>` / `FAIL <name>: expected N events got M, first difference at index i`. Exit 1 on any FAIL; no recordings → prints `no recordings with expected files` and exits 0.
Job `replay`: like `scenarios` (B6.5) but without `BVL_START_MODE`, runs this script.

### Steps
1. Implement the comparison as `compare(expected, actual) -> list[str]` (unit-test it with canned lists: equal, extra event, different order). 2. Script + job.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_replay_regression.py -q` → pass.
- [ ] With no recordings the script exits 0.
- [ ] With one recording + expected file from `--update`, a second run prints `OK <name>`.

### How to test without hardware
Recordings are files; needs A's replay pipeline.

### Out of scope
Producing recordings (A6.3, T5).

### Gotchas
- Timing in replay may jitter; compare event types/order only, not timestamps.

### If blocked
A's replay not ready: leave the card for later (stretch).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## B6.12 · Headless dashboard smoke test (Playwright)
**Role:** B (Platform) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B6.5, B2.9 · **Blocks:** none
**Covers (old IDs):** B6.12
**Read first:** role B §B6.12

### Goal
JS errors that only appear at runtime fail CI; a screenshot is uploaded as a test artifact (allowed by R9: test artifacts only).

### Files
- Create: `tools/ci/smoke_dashboard.py`; Modify: `.github/workflows/ci.yml` (job `smoke`)

### Interface (exact)
`python tools/ci/smoke_dashboard.py` (Playwright sync API, Chromium headless): opens `http://127.0.0.1:8000/?dev=1`, collects `console` messages of type `error` and `pageerror`, clicks `#dev-mode-sim` (accepts the `confirm` dialog), clicks `.dev-scenario[data-scenario="tailgate"]`, waits 6 s, asserts `#timeline li[data-type="badge.swipe"]` exists and `#mode-badge` text is `SIM`, saves `smoke.png`, exits 1 if any console error was seen. Job `smoke` (ubuntu): install requirements, `pip install playwright` and `playwright install --with-deps chromium`, start the backend (as in B6.5), run the script, then `actions/upload-artifact@v4` with `path: smoke.png` (test artifact only).

### Steps
1. Write script + job. 2. Run once locally.

### Acceptance criteria (all must pass)
- [ ] `python tools/ci/smoke_dashboard.py` exits 0 against a running sim backend and writes `smoke.png`.
- [ ] A deliberate `throw new Error("x")` in `dashboard/app.js` makes it exit 1 (verify, then revert).
- [ ] The `smoke` job is green; the artifact `smoke.png` is attached.

### How to test without hardware
CI.

### Out of scope
Visual regression.

### Gotchas
- `permissions: contents: read` stays (artifact upload needs no extra permission).
- Playwright download adds ~1 min: stretch only.

### If blocked
Drop it; `node --check` (B6.3) remains.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/<ID>`, branch `<issue#>-<ID>-<slug>`, local checks green, PR with `Closes #<issue#>`, squash merge.
