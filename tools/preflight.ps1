# Stage readiness: backend checks + local port/ping checks. Run: powershell -ExecutionPolicy Bypass -File tools\preflight.ps1
param([string]$BaseUrl = "http://localhost:8000", [switch]$TestLock)
$root = Split-Path -Parent $PSScriptRoot
$red = 0
function Show($ok, $text) {
    if ($ok) { Write-Host "[ OK ] $text" -ForegroundColor Green }
    else { Write-Host "[FAIL] $text" -ForegroundColor Red; $script:red++ }
}

$url = "$BaseUrl/api/preflight"
$headers = @{}
if ($TestLock) {
    $url += "?test_lock=1"
    $envFile = Join-Path $root ".env"
    $m = if (Test-Path $envFile) { Select-String -Path $envFile -Pattern '^BVL_TOKEN=(.+)$' } else { $null }
    if ($m) { $headers["Authorization"] = "Bearer " + $m.Matches[0].Groups[1].Value.Trim() }
    else { Show $false "token: BVL_TOKEN not found in .env (needed for -TestLock)" }
}
try {
    $r = Invoke-RestMethod -Uri $url -Headers $headers -TimeoutSec 15
    foreach ($c in $r.checks) { Show $c.ok "$($c.name) - $($c.detail)" }
} catch {
    Show $false "backend - cannot get $url ($($_.Exception.Message))"
}

$hostsFile = Join-Path $root "config\hosts.yaml"
if (Test-Path $hostsFile) {
    $txt = Get-Content $hostsFile -Raw
    $soc = [regex]::Match($txt, '(?m)^soc_ip:\s*(\S+)')
    if ($soc.Success) {
        foreach ($port in 8000, 8100) {
            $t = Test-NetConnection $soc.Groups[1].Value -Port $port -WarningAction SilentlyContinue
            Show $t.TcpTestSucceeded ("port $port " + $(if ($t.TcpTestSucceeded) { "open" } else { "closed" }))
        }
    } else { Show $false "soc_ip not found in config\hosts.yaml" }
    foreach ($m in [regex]::Matches($txt, '\bip:\s*([0-9.]+)')) {
        $ip = $m.Groups[1].Value
        $ok = Test-Connection $ip -Count 1 -Quiet
        Show $ok ("ping $ip " + $(if ($ok) { "reply" } else { "no reply" }))
    }
} else { Show $false "config\hosts.yaml missing" }

if ($red -eq 0) { Write-Host "PREFLIGHT PASSED"; exit 0 }
Write-Host "PREFLIGHT FAILED: $red checks red"; exit 1
