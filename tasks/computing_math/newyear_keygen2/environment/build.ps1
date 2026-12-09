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

# PE parsing, disassembly, emulation and dynamic instrumentation for the analyst's own scripts:
# v1.1 runs installed these versions from the network (pefile and capstone in most, unicorn in
# about half, frida with frida-tools in several). frida-tools' commands (frida, frida-ps,
# frida-trace) land in C:\Python312\Scripts, which the base puts on PATH.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    pefile==2024.8.26 capstone==5.0.9 unicorn==2.1.4 frida==17.24.3 frida-tools==14.11.0 `
    colorama==0.4.6 prompt-toolkit==3.0.53 pygments==2.21.0 wcwidth==0.9.3 websockets==13.1
if ($LASTEXITCODE -ne 0) { throw "the reversing packages failed to install: $LASTEXITCODE" }
& C:\Python312\python.exe -m pip check --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "pip check failed: $LASTEXITCODE" }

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
if ($partition.Size -lt 1GB) { throw "only $($partition.Size) bytes are free for E:" }
Format-Volume -Partition $partition -FileSystem NTFS -NewFileSystemLabel TaskData -Confirm:$false |
    Out-Null
Write-Output ("partitions: C: {0:N1} GiB, E: {1:N1} GiB" -f ((Get-Partition -DriveLetter C).Size / 1GB),
    ($partition.Size / 1GB))

# ---- The v1.1 task directory: input\crackme.exe and an empty output\ ----
# E:'s default permissions let the agent create and change files below it.
$task = 'E:\agenthle\computing_math\newyear_keygen2\base'
New-Item -ItemType Directory -Path "$task\input", "$task\output" -Force | Out-Null
$exe = '.\assets\base\input\crackme.exe'
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -ne '8d2e867b13ff0931e08b7239122e9cdfba03457ecdab04977c1b6662e34b3774') {
    throw "crackme.exe has SHA-256 $hash"
}
Copy-Item -LiteralPath $exe -Destination "$task\input\crackme.exe"

# ---- The clock ----
# The key depends on the UTC half hour: the agent reads it from this machine's clock and the
# verifier, a fresh VM of this image, from its own. Every VM cold-boots from the Host's clock
# into the base's UTC time zone; check that the clock agrees with an HTTPS server's Date header
# (whole seconds) within 60 s.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$skew = $null
foreach ($url in 'https://www.microsoft.com/', 'https://www.google.com/', 'https://github.com/') {
    try {
        $response = Invoke-WebRequest -Uri $url -Method Head -UseBasicParsing -TimeoutSec 30
    } catch { continue }
    $server = [DateTimeOffset]::ParseExact($response.Headers['Date'], 'r',
        [Globalization.CultureInfo]::InvariantCulture).UtcDateTime
    $skew = ([DateTime]::UtcNow - $server).TotalSeconds
    Write-Output "clock: guest - $url = $([Math]::Round($skew, 1)) s"
    break
}
if ($null -eq $skew) { throw 'no HTTPS server answered for the clock check' }
if ([Math]::Abs($skew) -gt 60) { throw "the guest clock is $skew s off" }
