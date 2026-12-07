# Starts the backend (:8000) in its own window. Does not elevate.
# Usage: .\start_soc.ps1 [-WhatIf]
[CmdletBinding(SupportsShouldProcess)]
param()

Set-Location $PSScriptRoot

$missing = @()
if (-not (Test-Path ".venv\Scripts\python.exe")) { $missing += "missing .venv (see README)" }
if (-not (Test-Path ".env")) { $missing += "missing .env (copy .env.example and fill BVL_TOKEN, BVL_SALT)" }
if ($missing) { $missing | ForEach-Object { Write-Host $_ }; exit 1 }

$py = ".venv\Scripts\python.exe"
$cmd = "$py -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000"
if ($PSCmdlet.ShouldProcess($cmd, "start")) {
    Start-Process powershell -ArgumentList '-NoExit', '-Command', $cmd
}
Write-Host "Dashboard: http://localhost:8000/"
