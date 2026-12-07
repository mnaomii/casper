# Stage readiness: the backend's own checks. Run: powershell -ExecutionPolicy Bypass -File tools\preflight.ps1
param([string]$BaseUrl = "http://localhost:8000")
$red = 0
function Show($ok, $text) {
    if ($ok) { Write-Host "[ OK ] $text" -ForegroundColor Green }
    else { Write-Host "[FAIL] $text" -ForegroundColor Red; $script:red++ }
}

$url = "$BaseUrl/api/preflight"
try {
    $r = Invoke-RestMethod -Uri $url -TimeoutSec 15
    foreach ($c in $r.checks) { Show $c.ok "$($c.name) - $($c.detail)" }
} catch {
    Show $false "backend - cannot get $url ($($_.Exception.Message))"
}

if ($red -eq 0) { Write-Host "PREFLIGHT PASSED"; exit 0 }
Write-Host "PREFLIGHT FAILED: $red checks red"; exit 1
