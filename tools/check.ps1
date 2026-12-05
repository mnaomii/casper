# Local mirror of CI (B6.1-B6.3). Run before every push / PR: tools\check.ps1
# In a worktree without its own .venv: $env:PYTHON = "..\..\polihack-v20\.venv\Scripts\python.exe"
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)

if ($env:PYTHON) { $py = $env:PYTHON }
elseif (Test-Path ".venv\Scripts\python.exe") { $py = ".venv\Scripts\python.exe" }
else { $py = "py" }

function Stop-OnFail($what) {
    if ($LASTEXITCODE -ne 0) { Write-Host "FAILED: $what"; exit 1 }
}

Write-Host "== .env not tracked"
git ls-files --error-unmatch .env 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Host ".env is tracked by git"; exit 1 }

Write-Host "== pytest"
& $py -m pytest
Stop-OnFail "pytest"

Write-Host "== pins"
& $py tools\ci\check_pins.py
Stop-OnFail "check_pins.py"

Write-Host "== contract"
$env:PYTHONPATH = "backend"
& $py tools\ci\check_contract.py
Stop-OnFail "check_contract.py"

Write-Host "== ruff"
# find_spec writes nothing to stderr (PS 5.1 turns native stderr into errors under Stop)
& $py -c "import importlib.util,sys; sys.exit(importlib.util.find_spec('ruff') is None)"
if ($LASTEXITCODE -ne 0) { Write-Host "ruff missing: pip install ruff"; exit 1 }
& $py -m ruff check --select E9,F .
Stop-OnFail "ruff"

Write-Host "== dashboard links"
# shortcut: skipped until B6.3 adds the script; drop this guard when it lands
if (Test-Path "tools\ci\check_dashboard.py") {
    & $py tools\ci\check_dashboard.py
    Stop-OnFail "check_dashboard.py"
} else {
    Write-Host "SKIP: tools/ci/check_dashboard.py not there yet (B6.3)"
}

if (Get-Command node -ErrorAction SilentlyContinue) {
    Write-Host "== node --check"
    foreach ($f in Get-ChildItem dashboard -Recurse -Filter *.js | Where-Object { $_.FullName -notmatch "node_modules" }) {
        node --check $f.FullName
        Stop-OnFail "node --check $($f.Name)"
    }
    Write-Host "== node --test"
    node --test dashboard/tests
    Stop-OnFail "node --test"
} else {
    Write-Host "WARNING: node missing, dashboard JS not checked (CI will check)"
}

Write-Host "== scenarios"
$port = & $py -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])"
$env:BVL_TOKEN = "check-token"; $env:BVL_SALT = "check-salt"; $env:BVL_START_MODE = "sim"
$backend = Start-Process $py -ArgumentList "-m uvicorn app:app --app-dir backend --host 127.0.0.1 --port $port" -PassThru -WindowStyle Hidden
try {
    & $py tools\ciun_scenarios.py --base "http://127.0.0.1:$port"
    $rc = $LASTEXITCODE
} finally {
    Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
}
if ($rc -ne 0) { Write-Host "FAILED: run_scenarios.py"; exit 1 }

Write-Host "ALL CHECKS PASSED"
