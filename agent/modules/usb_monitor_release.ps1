# Restore the USB mass-storage driver (card D3.4, contract section 17, R2).
# Run elevated; agent\release.ps1 calls it. Works with the agent dead and without Python.
$ErrorActionPreference = "Stop"
$statePath = Join-Path $PSScriptRoot "..\state.json"
$prev = 3
$state = $null
if (Test-Path $statePath) {
    try {
        $state = Get-Content $statePath -Raw | ConvertFrom-Json
        if ($null -ne $state.usbstor_start_prev) {
            $v = [int]$state.usbstor_start_prev
            if ($v -ge 0 -and $v -le 4) { $prev = $v }
        }
    } catch {
        Write-Warning "state.json unreadable: $($_.Exception.Message)"
        $state = $null
    }
}
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR" -Name "Start" -Value $prev -Type DWord
if ($null -ne $state -and $null -ne $state.PSObject.Properties["usbstor_start_prev"]) {
    $state.PSObject.Properties.Remove("usbstor_start_prev")
    $json = $state | ConvertTo-Json -Depth 10 -Compress
    [System.IO.File]::WriteAllText($statePath, $json, (New-Object System.Text.UTF8Encoding $false))
}
Write-Host "USBSTOR Start restored to $prev"
