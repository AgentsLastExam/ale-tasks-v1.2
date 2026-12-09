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

# Disassembly and PE parsing for the reverse-engineering route; most v1.1 runs installed these
# from the network.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    capstone==5.0.6 pefile==2024.8.26
if ($LASTEXITCODE -ne 0) { throw "capstone and pefile failed to install: $LASTEXITCODE" }

Set-AdminOnlyWrite 'C:\Python312' 'C:\Python312\python.exe'

# ---- E:, the v1.1 TaskData volume ----
# The instruction's path is on E:. Orbit extends C: to the end of the build VM's disk before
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

# ---- The v1.1 task directory: input/tris.exe and an empty output/ ----
$task = 'E:\agenthle\computing_math\tris_crackme\base'
New-Item -ItemType Directory -Path "$task\input", "$task\output" -Force | Out-Null
Copy-Item -LiteralPath .\assets\base\input\tris.exe -Destination "$task\input\tris.exe"
