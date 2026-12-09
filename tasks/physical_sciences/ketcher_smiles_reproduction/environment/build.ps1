$ErrorActionPreference = 'Stop'

# ---- common Windows layer: identical in every v1.1 Windows Task ----
# One Python for the agent, the base's C:\Python312, with the standard packages every Linux
# Task without a runtime of its own also gets.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
if ($LASTEXITCODE -ne 0) { throw "standard Python packages failed to install: $LASTEXITCODE" }
# Make a folder writable by administrators only, readable and executable by everyone else: the
# folder gets the grants with inheritance and everything below it is reset to inherit them.
# (icacls /T with (OI)(CI) grants leaves files with an empty ACL that no one can read.)
function Set-AdminOnlyWrite([string]$Path, [string]$Probe) {
    & icacls.exe $Path /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' `
        '*S-1-5-11:(OI)(CI)RX' /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "could not restrict ${Path}: $LASTEXITCODE" }
    & icacls.exe "$Path\*" /reset /T /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "could not reset the ACLs below ${Path}: $LASTEXITCODE" }
    $acl = (& icacls.exe $Probe | Out-String)
    if ($acl -notmatch 'Authenticated Users:\(I\)\(RX\)' -or $acl -match 'Authenticated Users:\(I\)\(M\)') {
        throw "unexpected ACL on ${Probe}: $acl"
    }
}
# C:\Python312 inherits modify rights for Authenticated Users from C:\, so the agent could plant
# code that later Python processes, a shared verifier's included, import. Restricted after the
# installs above and any Task packages below.
# ---- end of the common Windows layer ----

# ---- E:, the v1.1 TaskData volume ----
# The instruction's paths are on E:. Orbit extends C: to the end of the build VM's disk before
# this script runs, so E: takes the last 4097 MiB of C:, the size it had on the ALE build of this
# Task. Every Sandbox's disk is at least this image's, so C: keeps far more free than the Task's
# storage_mb and never needs to grow again.
$system = Get-Partition -DriveLetter C
if (Get-Volume -DriveLetter E -ErrorAction SilentlyContinue) { throw 'drive letter E: is already in use' }
Resize-Partition -DriveLetter C -Size ($system.Size - 4097MB)
$partition = New-Partition -DiskNumber $system.DiskNumber -UseMaximumSize -DriveLetter E `
    -GptType '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}'
if ($partition.Size -lt 1GB) { throw "only $($partition.Size) bytes are free for E:" }
Format-Volume -Partition $partition -FileSystem NTFS -NewFileSystemLabel TaskData -Confirm:$false |
    Out-Null
Write-Output ("partitions: C: {0:N1} GiB, E: {1:N1} GiB" -f ((Get-Partition -DriveLetter C).Size / 1GB),
    ($partition.Size / 1GB))

Set-AdminOnlyWrite 'C:\Python312' 'C:\Python312\python.exe'

# ---- Ketcher 3.18.0, served from this machine ----
# v1.1's shortcut opened EPAM's hosted Ketcher, 3.18.0 at the time of the v1.1 runs, which made
# the task depend on the internet, where the molecule's SMILES is also published. EPAM's
# standalone build of the same release runs entirely in the browser; a local web server serves
# it, because browsers do not run its WebAssembly from file:// pages.
$ketcher = 'C:\ProgramData\Ketcher'
Expand-Archive -LiteralPath .\assets\softwares\ketcher_standalone_3_18_0\ketcher-standalone-3.18.0.zip `
    -DestinationPath "$ketcher\app"
if (-not (Test-Path "$ketcher\app\index.html")) { throw 'the Ketcher archive has no index.html' }
@'
import functools
import http.server
import mimetypes
import os
import sys

# pythonw has no stderr, where http.server logs every request; the failed write would drop
# each connection unanswered.
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".js")
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=sys.argv[1])
http.server.ThreadingHTTPServer(("127.0.0.1", 8089), handler).serve_forever()
'@ | Set-Content -LiteralPath "$ketcher\serve.py" -Encoding ASCII
Set-AdminOnlyWrite $ketcher "$ketcher\serve.py"
$action = New-ScheduledTaskAction -Execute 'C:\Python312\pythonw.exe' `
    -Argument "`"$ketcher\serve.py`" `"$ketcher\app`""
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'Ketcher' -Action $action -Settings $settings `
    -Trigger (New-ScheduledTaskTrigger -AtStartup) -User 'SYSTEM' -RunLevel Highest | Out-Null
# Start the service as the image will and require it to serve the editor page and, whole and as
# JavaScript, its largest script, which carries the chemistry engine.
Start-ScheduledTask -TaskName 'Ketcher'
$served = $false
foreach ($attempt in 1..30) {
    Start-Sleep -Seconds 1
    try {
        $page = Invoke-WebRequest 'http://127.0.0.1:8089/index.html' -UseBasicParsing -TimeoutSec 5
        $served = $page.StatusCode -eq 200 -and $page.Content -match 'Ketcher'
        if ($served) { break }
    } catch { }
}
if (-not $served) { throw 'the Ketcher service did not serve index.html' }
$script = Get-ChildItem "$ketcher\app" -Recurse -Filter *.js | Sort-Object Length -Descending |
    Select-Object -First 1
$rel = $script.FullName.Substring("$ketcher\app\".Length).Replace('\', '/')
$page = Invoke-WebRequest "http://127.0.0.1:8089/$rel" -UseBasicParsing -TimeoutSec 30
if ($page.Headers['Content-Type'] -notlike 'text/javascript*' -or $page.RawContentLength -ne $script.Length) {
    throw "the Ketcher service sent $rel as $($page.Headers['Content-Type']), $($page.RawContentLength) bytes"
}
Stop-ScheduledTask -TaskName 'Ketcher'
Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" |
    Where-Object CommandLine -match 'serve\.py' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

# ---- Google Chrome, the default web browser of v1.1's image ----
# Google publishes only its current MSI, so the build installs a saved copy.
$msi = (Resolve-Path .\assets\softwares\google_chrome_157_0_8103_79\googlechromestandaloneenterprise64.msi).Path
$process = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart' -Wait -PassThru
if ($process.ExitCode -notin 0, 3010) { throw "Chrome installation exited $($process.ExitCode)" }
$chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) { throw "Chrome installation left no $chrome" }
$update = 'HKLM:\SOFTWARE\Policies\Google\Update'
New-Item $update -Force | Out-Null
New-ItemProperty $update -Name UpdateDefault -Value 0 -PropertyType DWord -Force | Out-Null
New-ItemProperty $update -Name AutoUpdateCheckPeriodMinutes -Value 0 -PropertyType DWord -Force | Out-Null
Get-ScheduledTask | Where-Object TaskName -match 'GoogleUpdater|GoogleUpdate' | Disable-ScheduledTask | Out-Null
$associations = "$env:SystemRoot\System32\DefaultAssociations.xml"
@'
<?xml version="1.0" encoding="UTF-8"?>
<DefaultAssociations>
  <Association Identifier="http" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier="https" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier=".htm" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier=".html" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier=".url" ProgId="InternetShortcut" ApplicationName="Internet Shortcut" />
</DefaultAssociations>
'@ | Set-Content -LiteralPath $associations -Encoding UTF8
$policy = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System'
New-Item $policy -Force | Out-Null
New-ItemProperty $policy -Name DefaultAssociationsConfiguration -Value $associations `
    -PropertyType String -Force | Out-Null
# Without this marker Chrome would first show its first-run screens.
$userData = Join-Path $env:ORBIT_HOME 'AppData\Local\Google\Chrome\User Data'
New-Item -ItemType Directory -Path $userData -Force | Out-Null
New-Item -ItemType File -Path (Join-Path $userData 'First Run') -Force | Out-Null

# ---- The v1.1 task directory ----
# input/ from the v1.1 data release, the shortcut pointed at the local Ketcher, an empty
# output/. E:'s default permissions let the agent create and change files below it.
$task = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy'
New-Item -ItemType Directory -Path "$task\input", "$task\software", "$task\output" -Force | Out-Null
Copy-Item -LiteralPath .\assets\7yy\input\structure.svg -Destination "$task\input\structure.svg"
"[InternetShortcut]`r`nURL=http://127.0.0.1:8089/index.html`r`n" |
    Set-Content -LiteralPath "$task\software\Ketcher.url" -Encoding ASCII -NoNewline
