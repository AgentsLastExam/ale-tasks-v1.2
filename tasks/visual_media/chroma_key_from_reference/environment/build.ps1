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

# OpenCV for the verifier, which decodes the delivered video with this Python; the agent may use
# it too, as v1.1 runs that installed it from the network did.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    opencv-python-headless==4.13.0.92
if ($LASTEXITCODE -ne 0) { throw "opencv-python-headless failed to install: $LASTEXITCODE" }
& C:\Python312\python.exe -c "import cv2, numpy; assert cv2.__version__ == '4.13.0', cv2.__version__"
if ($LASTEXITCODE -ne 0) { throw 'cv2 does not import' }

Set-AdminOnlyWrite 'C:\Python312' 'C:\Python312\python.exe'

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

function Assert-Sha256([string]$Path, [string]$Expected) {
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $Expected) { throw "$Path has SHA-256 $actual, expected $Expected" }
}

# ---- The v1.1 task directory ----
# input/ holds v1.1's clip and green preview, unchanged; software/ the shortcut the instruction
# names (below); output/ is empty. E:'s default permissions let the agent create and change
# files below it. Every input file gets one modification time, so file times say nothing about
# how the data was made.
$task = 'E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky'
New-Item -ItemType Directory -Path "$task\input", "$task\software", "$task\output" -Force | Out-Null
Assert-Sha256 .\assets\crane_flyingsky\input\input.mp4 '997d0f7681638db5db1a947b2221ccfed22ba72143ce883079e5eec36a7317d9'
Assert-Sha256 .\assets\crane_flyingsky\input\input.png '52f087724191061f43274de4c2449e9715a2b183349a4738561a4a0d2632abe4'
Copy-Item -LiteralPath .\assets\crane_flyingsky\input\input.mp4 -Destination "$task\input\input.mp4"
Copy-Item -LiteralPath .\assets\crane_flyingsky\input\input.png -Destination "$task\input\input.png"
$stamp = [DateTime]::new(2026, 10, 27, 0, 0, 0, [DateTimeKind]::Utc)
foreach ($item in Get-ChildItem -LiteralPath "$task\input" -Force) {
    $item.CreationTimeUtc = $stamp
    $item.LastWriteTimeUtc = $stamp
}

# >>> DaVinci Resolve
# ---- DaVinci Resolve 20.3.2 (free), the version v1.1's VM ran (20.3.2.9) ----
# The installer is Blackmagic's own zip, unchanged (assets\softwares\davinci_resolve_20_3_2\README.md
# gives its source and digest). Its bootstrapper installs Resolve, its Visual C++ runtimes and
# Blackmagic's shared components with /i /q /noreboot; a pending reboot (3010) is completed by
# the image build's own shutdown.
$resolveZip = '.\assets\softwares\davinci_resolve_20_3_2\DaVinci_Resolve_20.3.2_Windows.zip'
Assert-Sha256 $resolveZip 'e8343a9274a99599ab61f456b56441bbacb246553077d40fe05fdb9fb1ed9731'
# The unpacked bootstrapper and the installed program take about 10 GB of C: together.
$free = (Get-Volume -DriveLetter C).SizeRemaining
if ($free -lt 12GB) { throw "C: has only $([math]::Round($free / 1GB, 1)) GB free; Resolve needs about 12 GB to install" }
$unpack = Join-Path $env:TEMP 'resolve-installer'
Expand-Archive -LiteralPath $resolveZip -DestinationPath $unpack -Force
$setup = Get-ChildItem -LiteralPath $unpack -Filter 'DaVinci_Resolve_*_Windows.exe' | Select-Object -First 1
if ($null -eq $setup) { throw "no DaVinci_Resolve_*_Windows.exe in $resolveZip" }
$log = Join-Path $env:TEMP 'resolve-install.log'
$process = Start-Process -FilePath $setup.FullName -ArgumentList '/i', '/q', '/noreboot', '/Log', '/LogFile', "`"$log`"" `
    -Wait -PassThru
if ($process.ExitCode -notin 0, 3010) {
    if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 40 | Write-Host }
    throw "the Resolve installer exited with $($process.ExitCode)"
}
Remove-Item -LiteralPath $unpack -Recurse -Force
$resolveExe = 'C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe'
if (-not (Test-Path -LiteralPath $resolveExe)) { throw "the installer left no $resolveExe" }
$version = (Get-Item -LiteralPath $resolveExe).VersionInfo.FileVersion
if ($version -notmatch '^20\.3\.2') { throw "Resolve.exe reports version $version, expected 20.3.2" }

# ---- The shortcut the instruction names ----
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut("$task\software\DaVinci Resolve.lnk")
$link.TargetPath = $resolveExe
$link.WorkingDirectory = Split-Path -Parent $resolveExe
$link.Save()
if ($shell.CreateShortcut("$task\software\DaVinci Resolve.lnk").TargetPath -ne $resolveExe) {
    throw 'the Resolve shortcut does not point at Resolve.exe'
}

# ---- No Windows Firewall prompt at Resolve's first start ----
# Resolve listens for its collaboration and remote-render services; without a rule Windows asked
# every v1.1 run to "Allow access". The VM has no network either way.
New-NetFirewallRule -DisplayName 'DaVinci Resolve' -Direction Inbound -Program $resolveExe `
    -Action Allow -Profile Any | Out-Null
# <<< DaVinci Resolve
