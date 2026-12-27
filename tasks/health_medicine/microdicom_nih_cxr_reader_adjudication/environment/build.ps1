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

# DICOM reading and image work for the reader's own overlays: pydicom, which 22 v1.1 runs found
# missing and 21 installed from the network; Pillow, which most runs drew their overlays with
# (pinned at the version matplotlib brings); OpenCV, which runs used for contrast enhancement.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    pydicom==3.0.2 pillow==13.0.0 opencv-python-headless==5.0.0.93
if ($LASTEXITCODE -ne 0) { throw "pydicom, Pillow and OpenCV failed to install: $LASTEXITCODE" }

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

# Every file below is checked against a pinned SHA-256 before it is used.
function Assert-Sha256([string]$Path, [string]$Expected) {
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $Expected) { throw "$Path has SHA-256 $actual, expected $Expected" }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem

# ---- The v1.1 task directory ----
# input/ holds the regenerated cohort (environment/overrides: rules, manifest, the two readers'
# boxes, clinical notes; environment/assets/cohort: the DICOM studies, listed with their digests
# in cohort_dicom.sha256); software/ v1.1's launcher; output/ is empty. E:'s default permissions
# let the agent create and change files below it.
$task = 'E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base'
New-Item -ItemType Directory -Path "$task\input\dicom_cases", "$task\software", "$task\output" -Force |
    Out-Null
Copy-Item -Path .\overrides\input\* -Destination "$task\input" -Recurse -Force
$studies = @{}
foreach ($line in Get-Content -LiteralPath .\cohort_dicom.sha256) {
    $digest, $name = $line -split '\s+\*?', 2
    $studies[$name] = $digest
}
$shipped = @(Get-ChildItem -LiteralPath .\assets\cohort\dicom_cases -File | ForEach-Object Name)
if ((@($studies.Keys | Sort-Object) -join ',') -ne (@($shipped | Sort-Object) -join ',')) {
    throw "assets\cohort\dicom_cases holds $($shipped -join ', '), not the listed studies"
}
foreach ($name in $studies.Keys) {
    Assert-Sha256 ".\assets\cohort\dicom_cases\$name" $studies[$name]
    Copy-Item -LiteralPath ".\assets\cohort\dicom_cases\$name" -Destination "$task\input\dicom_cases\$name"
}
$manifest = @(Import-Csv -LiteralPath "$task\input\case_manifest.tsv" -Delimiter "`t")
foreach ($case in $manifest) {
    foreach ($file in $case.study_file, $case.clinical_note_file) {
        if (-not (Test-Path -LiteralPath (Join-Path "$task\input" $file))) { throw "the manifest's $file is missing" }
    }
}
$launcher = '.\assets\base\software\launch_mdicom.cmd'
Assert-Sha256 $launcher '5af90b74ddca83f9bd7c43b1752b079a7407009267f186efd0dbadcbba363191'
Copy-Item -LiteralPath $launcher -Destination "$task\software\launch_mdicom.cmd"

# ---- MicroDicom DICOM Viewer 2025.3 (64-bit), where launch_mdicom.cmd expects it ----
# The publisher's portable package, microdicom-2025.3-x64.zip from
# https://www.microdicom.com/downloads/Software/ (2025.3.0.4183, as in v1.1's image). MicroDicom
# publishes no digest; this is the file downloaded on 2026-11-19.
$zip = '.\assets\softwares\microdicom_2025_3\microdicom-2025.3-x64.zip'
Assert-Sha256 $zip '4f048261cc958f9132a43b633b38f71dbe64624cbeefa24bcf7d1cb104246555'
$mdicom = "$env:ProgramFiles\MicroDicom"
if (Test-Path -LiteralPath $mdicom) { throw "$mdicom already exists" }
[IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path -LiteralPath $zip).Path, $mdicom)
$version = (Get-Item -LiteralPath "$mdicom\mDicom.exe").VersionInfo
if ($version.FileVersion -notmatch '^2025\.3\.0\.4183') { throw "unexpected mDicom.exe version: $($version.FileVersion)" }

# Three dialogs greet MicroDicom's first start until they are answered, each blocking the viewer
# behind it. It asks to become the default DICOM viewer; it asks to be registered; and it checks
# microdicom.com for a newer version at every start and, finding one, opens "New version ... is
# ready for download" until "Always check for update" is cleared, which v1.1's agents met. They
# are preset here as a user's answers would leave them: No to the default viewer and the cleared
# checkbox are attributes of its settings.xml; registering for non-commercial use ("I confirm that
# I will use it for non-commercial", then Finish) writes C:\ProgramData\MicroDicom\license.lic,
# these 60 bytes, recorded from that answer given as the agent in a VM of this image.
$settings = "$mdicom\settings\settings.xml"
$xml = [IO.File]::ReadAllText($settings)
foreach ($name in 'alwaysCheckForUpdate', 'showDefaultViewerDialog') {
    if (([regex]::Matches($xml, "$name=`"true`"")).Count -ne 1) { throw "no $name setting in $settings" }
    $xml = $xml.Replace("$name=`"true`"", "$name=`"false`"")
}
[IO.File]::WriteAllText($settings, $xml)
$registration = "$env:ProgramData\MicroDicom"
New-Item -ItemType Directory -Path $registration -Force | Out-Null
[IO.File]::WriteAllBytes("$registration\license.lic",
    [Convert]::FromBase64String('PSYjMCYgPiw/MCAsP0MjPCcuPCQgNjsuOighEyQkMDsiNyAuPCRjMCYgWSciPSoiPiQoISokMiUSOCw0'))
