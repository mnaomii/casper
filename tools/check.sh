#!/usr/bin/env bash
# Local mirror of CI (B6.1-B6.3). Run before every push / PR.
set -euo pipefail
PY="${PYTHON:-python3}"
cd "$(dirname "$0")/.."

echo "== .env not tracked"
if git ls-files --error-unmatch .env >/dev/null 2>&1; then echo ".env is tracked by git"; exit 1; fi

echo "== pytest"
"$PY" -m pytest

echo "== pins"
"$PY" tools/ci/check_pins.py

echo "== contract"
PYTHONPATH=backend "$PY" tools/ci/check_contract.py

echo "== ruff"
if ! "$PY" -m ruff --version >/dev/null 2>&1; then
  echo "ruff missing: pip install ruff"
  exit 1
fi
"$PY" -m ruff check --select E9,F .

echo "== dashboard links"
# shortcut: skipped until B6.3 adds the script; drop this guard when it lands
if [ -f tools/ci/check_dashboard.py ]; then
  "$PY" tools/ci/check_dashboard.py
else
  echo "SKIP: tools/ci/check_dashboard.py not there yet (B6.3)"
fi

if command -v node >/dev/null 2>&1; then
  echo "== node --check"
  while IFS= read -r -d '' f; do
    node --check "$f"
  done < <(find dashboard -name '*.js' -not -path '*/node_modules/*' -print0)
  echo "== node --test"
  node --test dashboard/tests
else
  echo "WARNING: node missing, dashboard JS not checked (CI will check)"
fi

echo "== scenarios"
PORT=$("$PY" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])")
BVL_TOKEN=check-token BVL_SALT=check-salt BVL_START_MODE=sim "$PY" -m uvicorn app:app --app-dir backend   --host 127.0.0.1 --port "$PORT" >/dev/null 2>&1 &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT
BVL_TOKEN=check-token "$PY" tools/ci/run_scenarios.py --base "http://127.0.0.1:$PORT"

echo "ALL CHECKS PASSED"
