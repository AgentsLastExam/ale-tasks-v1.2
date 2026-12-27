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

# What v1.1 runs used for this Task: PyMuPDF (fitz) and pypdf to read the datasheet, Pillow and
# pyautogui for screenshots and the GUI. Versions: PyMuPDF and Pillow as v1.1 runs printed them.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    PyMuPDF==1.27.2 pillow==12.2.0 pypdf==6.21.4 PyMsgBox==2.0.1 pyperclip==1.11.0
if ($LASTEXITCODE -ne 0) { throw "the Task's Python packages failed to install: $LASTEXITCODE" }
# The base already has pyautogui and five of its dependencies in the agent's per-user
# site-packages, at these versions; they go into C:\Python312 as well, so that the one
# interpreter has them whichever site directories a run uses (python -I skips the user's).
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    --ignore-installed --no-deps PyAutoGUI==0.9.54 pytweening==1.2.0 pyscreeze==1.0.1 `
    PyGetWindow==0.0.9 MouseInfo==0.1.3 PyRect==0.2.0
if ($LASTEXITCODE -ne 0) { throw "pyautogui failed to install: $LASTEXITCODE" }
$check = (& C:\Python312\python.exe -I -c "import fitz, PIL, pypdf, pyautogui, pyscreeze, pymsgbox; print(pyautogui.__file__)" 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0 -or $check -notmatch 'C:\\Python312\\Lib\\site-packages\\pyautogui') { throw "pyautogui is not in C:\Python312: $check" }

Set-AdminOnlyWrite 'C:\Python312' 'C:\Python312\python.exe'

# Every file below is checked against a pinned SHA-256 before it is used.
function Assert-Sha256([string]$Path, [string]$Expected) {
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $Expected) { throw "$Path has SHA-256 $actual, expected $Expected" }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
function Expand-Zip([string]$Zip, [string]$Destination) {
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    [IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path -LiteralPath $Zip).Path, $Destination)
}
$agent = Split-Path -Leaf $env:ORBIT_HOME
function Set-AgentOwner([string]$Path) {
    & icacls.exe $Path /setowner $agent /T /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "could not give $Path to ${agent}: $LASTEXITCODE" }
}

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
if ($partition.Size -lt 4GB) { throw "only $($partition.Size) bytes are free for E:" }
Format-Volume -Partition $partition -FileSystem NTFS -NewFileSystemLabel TaskData -Confirm:$false |
    Out-Null
Write-Output ("partitions: C: {0:N1} GiB, E: {1:N1} GiB" -f ((Get-Partition -DriveLetter C).Size / 1GB),
    ($partition.Size / 1GB))

# ---- The v1.1 task directory: pinned inputs and an empty output/ ----
# v1.1's software\LTspice.lnk pointed at D:\LTspice\LTspice.exe, which never existed; it is left
# out, and the Start menu and desktop get working shortcuts below.
$task = 'E:\agenthle\engineering\Analog_Active\Analog_Active_v1'
New-Item -ItemType Directory -Path "$task\input", "$task\output" -Force | Out-Null
$inputs = @{
    'circuit.asc'           = 'dd270d19c22a1338c2086651299ebfadfe2f39a505d67b42ae95f89c944c7160'
    'design_spec.txt'       = 'ed60fae7f11d76b1af38fee39fa542a5b88d106136de4e9b33485b5f98589b39'
    'ltm4648_datasheet.pdf' = 'a372781854a5573beacd629efd8bfb0ce702fd67dc359cb8059c3a2723a8c093'
}
foreach ($name in $inputs.Keys) {
    Assert-Sha256 ".\assets\Analog_Active_v1\input\$name" $inputs[$name]
    Copy-Item -LiteralPath ".\assets\Analog_Active_v1\input\$name" -Destination "$task\input\$name"
}
Add-Content -LiteralPath "$task\input\design_spec.txt" -Encoding UTF8 -Value @'

Keep an active 1 ms startup transient in the saved schematic. Local simulation is recommended, not required. The verifier measures the first rise to 99% of target, no later than 0.62 ms; this is not a sustained 1% settling band.
Over 0.7-1.0 ms the verifier checks time-average voltage (within 5%), time-average total resistive load current (within 10%) and peak-to-peak ripple. Size the equivalent load to within 1% of nominal. See the task instruction for schematic and value conventions.
'@

# ---- LTspice 26.0.2, where its per-user installer puts it ----
# The program folder is v1.1's (LTspice.exe 26.0.2.1, taken from the v1.1 Windows image), with
# one change: examples.zip lacks examples\Applications\LTM4648.asc, the vendor's own design of
# this module, which the starter is cut from. The library and the examples are unpacked into
# %LOCALAPPDATA%\LTspice as LTspice keeps them, without that one example.
$program = Join-Path $env:ORBIT_HOME 'AppData\Local\Programs\ADI\LTspice'
$data = Join-Path $env:ORBIT_HOME 'AppData\Local\LTspice'
foreach ($old in $program, $data) {
    if (Test-Path -LiteralPath $old) { throw "$old already exists" }
}
$programZip = '.\assets\softwares\ltspice_26_0_2\LTspice-26.0.2.1-program.zip'
Assert-Sha256 $programZip '8bb0e59bcf131b84bdca0eaa064f63f00a3ac4e46087b009a753d78cdf20f75c'
Expand-Zip $programZip $program
Assert-Sha256 "$program\LTspice.exe" 'a94eb1789084db9f46375cce05110e03578f9cdb931867a0faaca5b200793f06'
Assert-Sha256 "$program\lib.zip" '5e50d4de204b1bd2f67f5f5e2c0b74c172075056351278fb3038cd790b4f3f21'
Assert-Sha256 "$program\examples.zip" '8a705642e6ffeb2328911d286bd9dfaadc20172036ff1f56406cf531c9519051'
Expand-Zip "$program\lib.zip" $data
Expand-Zip "$program\examples.zip" $data
Copy-Item -LiteralPath "$program\lib.zip", "$program\examples.zip" -Destination $data
Copy-Item -LiteralPath '.\assets\softwares\ltspice_26_0_2\ChangeLog.txt' -Destination "$data\ChangeLog.txt"
Assert-Sha256 "$data\ChangeLog.txt" '944299ab94ce891b478f595301e9d0c1895fc8796f852b3ee7c6b6fc40491e26'
Assert-Sha256 "$data\lib\sub\LTM4648.sub" 'fd527c44c5fba728fdb0f63534336ba61e274cf9df1394470ee4017db98c6c55'
Assert-Sha256 "$data\lib\sym\PowerProducts\LTM4648.asy" '982ba8d6bc42537a701e792fa9ad8013af10d2a6c320fba64c801216cfb28c2a'
if (Test-Path -LiteralPath "$data\examples\Applications\LTM4648.asc") { throw 'the vendor LTM4648 example is still there' }
if (-not (Test-Path -LiteralPath "$data\examples\Applications\LTM4600.asc")) { throw 'the examples were not unpacked' }
Set-AgentOwner $program
Set-AgentOwner $data

# LTspice's settings for the agent, as answering its first-run questions would leave them:
# CaptureAnalytics=false answers the usage-analytics consent prompt, which otherwise blocks
# even batch runs (-b); a LastWebUpdateQuery in the future keeps the "Sync Release" prompt from
# opening, which it does when the last library sync is old and which cannot succeed offline;
# LastRunVersion and HighestRunVersion at 26.0.2 keep the "Tool Change Log" window, which a
# first start of a newer version opens over the schematic, closed.
# No recent files, no other state. LTspice adds its own defaults on first start.
$ini = Join-Path $env:ORBIT_HOME 'AppData\Roaming\LTspice.ini'
if (Test-Path -LiteralPath $ini) { throw "$ini already exists" }
("[Options]`r`nCaptureAnalytics=false`r`nLastWebUpdateQuery=4102444800`r`n" +
 "LastRunVersion=26.0.2`r`nHighestRunVersion=26.0.2`r`n") |
    Set-Content -LiteralPath $ini -Encoding ASCII -NoNewline
Set-AgentOwner $ini

# Opening a schematic opens LTspice, as the instruction's Start-Process does.
$classes = 'HKLM:\SOFTWARE\Classes'
New-Item -Path "$classes\.asc" -Force | Out-Null
Set-ItemProperty -Path "$classes\.asc" -Name '(default)' -Value 'LTspice.Schematic'
New-Item -Path "$classes\LTspice.Schematic\DefaultIcon" -Force | Out-Null
Set-ItemProperty -Path "$classes\LTspice.Schematic" -Name '(default)' -Value 'LTspice Schematic'
Set-ItemProperty -Path "$classes\LTspice.Schematic\DefaultIcon" -Name '(default)' -Value "`"$program\LTspice.exe`",0"
New-Item -Path "$classes\LTspice.Schematic\shell\open\command" -Force | Out-Null
Set-ItemProperty -Path "$classes\LTspice.Schematic\shell\open\command" -Name '(default)' `
    -Value "`"$program\LTspice.exe`" `"%1`""

# Start menu and desktop shortcuts, as the installer makes them.
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in (Join-Path $env:ORBIT_HOME 'AppData\Roaming\Microsoft\Windows\Start Menu\Programs'),
                    (Join-Path $env:ORBIT_HOME 'Desktop')) {
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $link = $shell.CreateShortcut((Join-Path $folder 'LTspice.lnk'))
    $link.TargetPath = "$program\LTspice.exe"
    $link.WorkingDirectory = $program
    $link.Save()
    Set-AgentOwner (Join-Path $folder 'LTspice.lnk')
}

# ---- pdftotext: poppler 26.09.0 for Windows on PATH ----
# Three v1.1 runs read the datasheet with pdftotext (MiKTeX's copy, which is not installed here).
# Digest: the release asset's SHA-256 as GitHub lists it.
$popplerZip = '.\assets\softwares\poppler_26_09_0\Release-26.09.0-0.zip'
Assert-Sha256 $popplerZip '7a6f256a0ddf7536182246a5733331bf4677cbcc34f4663774947ad34556c8d0'
Expand-Zip $popplerZip $env:ProgramFiles
$poppler = "$env:ProgramFiles\poppler-26.09.0\Library\bin"
$machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
if ($poppler -notin $machinePath.Split(';')) {
    [Environment]::SetEnvironmentVariable('Path', $machinePath.TrimEnd(';') + ";$poppler", 'Machine')
}
$version = (& cmd.exe /c "`"$poppler\pdftotext.exe`" -v 2>&1" | Out-String)
if ($version -notmatch 'pdftotext version 26\.09\.0') { throw "unexpected pdftotext -v: $version" }
& "$poppler\pdftotext.exe" -l 1 "$task\input\ltm4648_datasheet.pdf" "$env:TEMP\ds.txt"
if ($LASTEXITCODE -ne 0 -or (Get-Content -Raw "$env:TEMP\ds.txt") -notmatch 'LTM4648') {
    throw "pdftotext could not read the datasheet: $LASTEXITCODE"
}
Remove-Item -LiteralPath "$env:TEMP\ds.txt"

# ---- no Chocolatey ----
# The base builds with Chocolatey, which offline can only fail; v1.1's runs tried it.
$choco = [Environment]::GetEnvironmentVariable('ChocolateyInstall', 'Machine')
if ($choco -and (Test-Path -LiteralPath $choco)) { Remove-Item -LiteralPath $choco -Recurse -Force }
foreach ($scope in 'Machine', 'User') {
    foreach ($name in 'ChocolateyInstall', 'ChocolateyLastPathUpdate', 'ChocolateyToolsLocation') {
        [Environment]::SetEnvironmentVariable($name, $null, $scope)
    }
    $path = [Environment]::GetEnvironmentVariable('Path', $scope)
    if ($path) {
        $kept = @($path.Split(';') | Where-Object { $_ -and $_ -notmatch 'chocolatey' })
        [Environment]::SetEnvironmentVariable('Path', ($kept -join ';'), $scope)
    }
}
