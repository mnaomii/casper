# Starts backend (:8000), portal (:8100) and AP scanner, each in its own window. Does not elevate.
# Usage: .\start_soc.ps1 [-NoScanner] [-WhatIf]
[CmdletBinding(SupportsShouldProcess)]
param([switch]$NoScanner)

Set-Location $PSScriptRoot

$missing = @()
if (-not (Test-Path ".venv\Scripts\python.exe")) { $missing += "missing .venv (see README Setup)" }
if (-not (Test-Path ".env")) { $missing += "missing .env (copy .env.example and fill BVL_TOKEN, BVL_SALT)" }
if ($missing) { $missing | ForEach-Object { Write-Host $_ }; exit 1 }

$py = ".venv\Scripts\python.exe"
$cmds = @(
    "$py -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000",
    "$py -m uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100"
)
if (-not $NoScanner) {
    if (Test-Path "radio\ap_scanner.py") { $cmds += "$py radio\ap_scanner.py" }
    else { Write-Host "radio\ap_scanner.py not found: scanner skipped" }
}

foreach ($c in $cmds) {
    Start-Process powershell -ArgumentList '-NoExit', '-Command', $c
}

$ip = "<soc_ip>"
if (Test-Path "config\hosts.yaml") {
    $m = Select-String -Path "config\hosts.yaml" -Pattern '^soc_ip:\s*(\S+)' | Select-Object -First 1
    if ($m) { $ip = $m.Matches[0].Groups[1].Value }
}
Write-Host "Dashboard: http://${ip}:8000/"
