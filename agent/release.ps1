# Emergency release of DESK-01 isolation (card C1.7, contract section 17, R2).
# Works with the agent dead and without Python. Run from an elevated PowerShell:
#   powershell -ExecutionPolicy Bypass -File agent\release.ps1
$ErrorActionPreference = 'Continue'

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Output 'ERROR: run this in an elevated PowerShell (Run as administrator)'
    exit 1
}

$validNames = @('Domain', 'Private', 'Public')
$validEnabled = @('True', 'False')
$validActions = @('Allow', 'Block', 'NotConfigured')

$state = Join-Path $PSScriptRoot 'state.json'
$data = $null
if (Test-Path -LiteralPath $state) {
    try {
        $data = Get-Content -LiteralPath $state -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        Write-Warning "state.json unreadable: $($_.Exception.Message)"
        $data = $null
    }
}

$restored = 0
if ($data -ne $null -and $data.PSObject.Properties.Name -contains 'firewall_profiles' -and $data.firewall_profiles) {
    foreach ($p in @($data.firewall_profiles)) {
        $name = [string]$p.Name
        $enabled = [string]$p.Enabled
        $action = [string]$p.DefaultOutboundAction
        if (($validNames -cnotcontains $name) -or ($validEnabled -cnotcontains $enabled) -or ($validActions -cnotcontains $action)) {
            Write-Warning 'skipping an invalid saved profile entry'
            continue
        }
        Set-NetFirewallProfile -Profile $name -Enabled $enabled -DefaultOutboundAction $action
        Write-Output "restored ${name}: Enabled=$enabled DefaultOutboundAction=$action"
        $restored++
    }
}
if ($restored -eq 0) {
    Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True -DefaultOutboundAction Allow
    Write-Output 'no saved state: applied defaults (Allow)'
}

Remove-NetFirewallRule -Group 'BVL' -ErrorAction SilentlyContinue
Write-Output 'removed BVL firewall rules'

if ($data -ne $null) {
    $keep = [ordered]@{}
    foreach ($prop in $data.PSObject.Properties) {
        if ($prop.Name -ne 'firewall_profiles' -and $prop.Name -ne 'isolated_at') {
            $keep[$prop.Name] = $prop.Value
        }
    }
    $json = ConvertTo-Json -InputObject $keep -Depth 10 -Compress
    [System.IO.File]::WriteAllText($state, $json, (New-Object System.Text.UTF8Encoding $false))
}

Get-ChildItem -Path (Join-Path $PSScriptRoot 'modules') -Filter '*_release.ps1' -ErrorAction SilentlyContinue |
    Sort-Object Name | ForEach-Object {
        $scriptName = $_.Name
        Write-Output "running $scriptName"
        try { & $_.FullName } catch { Write-Warning "$scriptName failed: $($_.Exception.Message)" }
    }

Get-NetFirewallProfile | Select-Object Name,Enabled,DefaultOutboundAction | Format-Table -AutoSize
exit 0
