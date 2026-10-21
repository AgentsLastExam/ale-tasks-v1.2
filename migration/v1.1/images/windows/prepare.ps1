param(
    [Parameter(Mandatory = $true)][string]$GuestdSource,
    [Parameter(Mandatory = $true)][string]$DriverInstaller,
    [string]$AgentUser = 'User',
    [string]$CuaDriverVersion = '0.12.6',
    [switch]$RemoveReferenceArchives
)

# Run inside a disposable copy of the v1.1 Windows disk, as its desktop user.
# Preserve installed task software and both disk partitions; the general ALE
# Windows base cleanup removes software that some v1.1 tasks require.
$ErrorActionPreference = 'Stop'
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run in an elevated interactive desktop session.'
}
if ([Environment]::UserName -ne $AgentUser) { throw "Run as desktop user $AgentUser." }
foreach ($file in 'main.py', 'protocol.py', 'gui.py') {
    if (-not (Test-Path -LiteralPath (Join-Path $GuestdSource $file) -PathType Leaf)) {
        throw "Guestd source is missing required file: $file"
    }
}
if (-not (Test-Path -LiteralPath $DriverInstaller)) { throw 'Cua Driver installer is missing.' }
if (-not (Test-Path -LiteralPath 'E:\agenthle')) { throw 'The v1.1 task data volume is missing.' }
if ($RemoveReferenceArchives) {
    # The frozen v1.1 provider extracts protected references into the direct
    # <domain>/<task>/<variant>/reference directory. Do not delete an unknown
    # directory automatically: stop before modifying the image so an operator
    # can inspect and remove it on a disposable build.
    $rootPath = 'E:\agenthle'
    $archives = @()
    $rootItem = Get-Item -LiteralPath $rootPath -Force
    if (($rootItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Cannot audit task tree through a reparse point: $rootPath"
    }
    foreach ($domain in @(Get-ChildItem -LiteralPath $rootPath -Force)) {
        if (($domain.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Cannot audit task tree through a reparse point: $($domain.FullName)"
        }
        if (-not $domain.PSIsContainer) { continue }
        foreach ($task in @(Get-ChildItem -LiteralPath $domain.FullName -Force)) {
            if (($task.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Cannot audit task tree through a reparse point: $($task.FullName)"
            }
            if (-not $task.PSIsContainer) { continue }
            foreach ($variant in @(Get-ChildItem -LiteralPath $task.FullName -Force)) {
                if (($variant.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                    throw "Cannot audit task tree through a reparse point: $($variant.FullName)"
                }
                if (-not $variant.PSIsContainer) { continue }
                foreach ($entry in @(Get-ChildItem -LiteralPath $variant.FullName -Force)) {
                    if ($entry.Name -ieq 'reference') {
                        throw "Inspect and remove the existing protected reference before preparing: $($entry.FullName)"
                    }
                    if ($entry.Name -ieq 'reference.7z') {
                        if (($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0 -or $entry.PSIsContainer) {
                            throw "Cannot remove non-regular reference archive: $($entry.FullName)"
                        }
                        $archives += $entry.FullName
                    }
                }
            }
        }
    }
}
$python = 'C:\Python312\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Expected v1.1 Python 3.12 is missing.' }
& $python -c 'import sys; assert sys.version_info >= (3, 12), sys.version'
if ($LASTEXITCODE -ne 0) { throw 'Python version check failed.' }
$node = "C:\Users\$AgentUser\node-v24.12.0-win-x64"
foreach ($file in 'node.exe', 'npm.cmd') {
    if (-not (Test-Path -LiteralPath (Join-Path $node $file))) { throw "Expected v1.1 Node runtime missing: $file" }
}

$root = "$env:ProgramData\ALE"
$guestd = Join-Path $root 'guestd'
$setup = Join-Path $root 'setup'
$verify = Join-Path $root 'verify'
New-Item -ItemType Directory -Path $guestd, $setup, $verify -Force | Out-Null
Copy-Item -Path (Join-Path $GuestdSource '*.py') -Destination $guestd -Force
& icacls.exe $root /inheritance:r /grant:r 'SYSTEM:(OI)(CI)(F)' 'Administrators:(OI)(CI)(F)' "${AgentUser}:(OI)(CI)(RX)" | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not set guestd permissions.' }
foreach ($stage in $setup, $verify) {
    & icacls.exe $stage /inheritance:r /grant:r 'SYSTEM:(OI)(CI)(F)' 'Administrators:(OI)(CI)(F)' "${AgentUser}:(OI)(CI)(M)" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not set stage permissions for $stage." }
}

$driver = "$env:LOCALAPPDATA\Programs\Cua\cua-driver\bin\cua-driver.exe"
$installed = if (Test-Path -LiteralPath $driver) { (& $driver --version 2>$null) -join ' ' } else { '' }
if ($installed -notmatch [regex]::Escape($CuaDriverVersion)) {
    $env:CUA_DRIVER_RS_VERSION = $CuaDriverVersion
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $DriverInstaller -Release $CuaDriverVersion -NoAutoStart
    if ($LASTEXITCODE -ne 0) { throw "Cua Driver install failed: $LASTEXITCODE" }
}
if (-not (Test-Path -LiteralPath $driver) -or ((& $driver --version) -join ' ') -notmatch [regex]::Escape($CuaDriverVersion)) {
    throw "Cua Driver $CuaDriverVersion was not installed."
}

$account = "$env:COMPUTERNAME\$AgentUser"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $account
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 3650)
$admin = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Highest
$limited = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Limited
$driverAction = New-ScheduledTaskAction -Execute $driver -Argument 'serve --permission-mode unrestricted --dangerously-bypass-approvals'
Register-ScheduledTask -TaskName 'ALE Cua Driver' -Action $driverAction -Trigger $trigger -Principal $admin -Settings $settings -Force | Out-Null

$start = Join-Path $root 'start-guestd.ps1'
@"
`$env:ALE_AGENT_USER = "$AgentUser"
`$env:ALE_AGENT_HOME = "C:\Users\$AgentUser"
`$env:ALE_GUI = "true"
`$env:ALE_CUA_DRIVER = "$driver"
`$env:PATH = "$node;`$env:PATH"
& "$python" "$guestd\main.py" --tcp 0.0.0.0:7411
"@ | Set-Content -LiteralPath $start -Encoding UTF8
$guestAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`""
Register-ScheduledTask -TaskName 'ALE Guestd' -Action $guestAction -Principal $limited -Settings $settings -Force | Out-Null

$session = Join-Path $root 'start-session.ps1'
@"
if ((Get-CimInstance Win32_ComputerSystemProduct).IdentifyingNumber -eq "ale-sudo") {
    & "$start"
} else {
    Start-ScheduledTask -TaskName "ALE Guestd"
}
"@ | Set-Content -LiteralPath $session -Encoding UTF8
$sessionAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$session`""
Register-ScheduledTask -TaskName 'ALE Guestd Session' -Action $sessionAction -Trigger $trigger -Principal $admin -Settings $settings -Force | Out-Null
Get-NetFirewallRule -DisplayName 'ALE guestd' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName 'ALE guestd' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 7411 -RemoteAddress 172.30.0.1 | Out-Null

if ($RemoveReferenceArchives) {
    # Only frozen v1.1 variant-root archives are in scope. This is not a
    # whole-image security audit and does not cover references elsewhere.
    foreach ($archive in $archives) { Remove-Item -LiteralPath $archive -Force }
    Write-Host "Removed $($archives.Count) variant-root reference archives from the image."
}
Start-ScheduledTask -TaskName 'ALE Cua Driver'
Start-ScheduledTask -TaskName 'ALE Guestd Session'
Write-Host 'Installed ALE guestd and Cua Driver; reboot and verify before publishing the image.'
