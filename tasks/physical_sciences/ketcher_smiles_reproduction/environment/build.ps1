$ErrorActionPreference = 'Stop'

# ---- v1.1 Windows userland: identical in every v1.1 Windows Task ----
# v1.1's agent ran `python` from a system Python 3.12 with these packages, at these versions;
# the base's Python 3.12 gets the same. torch 2.6.0+cu124 and torchvision 0.21.0+cu124, 4 GB
# of v1.1's 4.6 GB, are left out: no v1.1 Windows baseline imported either.
& C:\Python312\python.exe -m pip install --no-cache-dir --disable-pip-version-check `
    numpy==2.4.4 pillow==12.2.0 sympy==1.13.1 networkx==3.6.1 jinja2==3.1.6 markupsafe==3.0.3 `
    mpmath==1.3.0 filelock==3.29.0 fsspec==2026.4.0 typing_extensions==4.15.0
if ($LASTEXITCODE -ne 0) { throw "v1.1 Python packages failed to install: $LASTEXITCODE" }
# ---- end of the v1.1 Windows userland ----

# ---- E:, the v1.1 TaskData volume ----
# v1.1 kept task data on a 12 GiB NTFS partition labelled TaskData on the system disk, after
# C:, mounted as E:. The base's C: cannot shrink (its minimum supported size is its size), so
# E: takes the free space at the end of the base's disk, 4 GiB.
$system = Get-Partition -DriveLetter C
if (Get-Volume -DriveLetter E -ErrorAction SilentlyContinue) { throw 'drive letter E: is already in use' }
$partition = New-Partition -DiskNumber $system.DiskNumber -UseMaximumSize -DriveLetter E `
    -GptType '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}'
if ($partition.Size -lt 1GB) { throw "only $($partition.Size) bytes are free for E:" }
Format-Volume -Partition $partition -FileSystem NTFS -NewFileSystemLabel TaskData -Confirm:$false |
    Out-Null

# ---- The v1.1 task directory ----
# input/ and software/ from the v1.1 data release, without the encrypted reference archive.
# v1.1's runner made output/ before the agent started (ale_run task_data/baked_in_sandbox.py).
$task = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy'
New-Item -ItemType Directory -Path "$task\input", "$task\software" -Force | Out-Null
Copy-Item -LiteralPath .\assets\7yy\input\structure.svg -Destination "$task\input\structure.svg"
Copy-Item -LiteralPath .\assets\7yy\software\Ketcher.url -Destination "$task\software\Ketcher.url"
(Get-Item -LiteralPath "$task\input\structure.svg").LastWriteTimeUtc = [datetime]'2026-05-13T23:43:43Z'
(Get-Item -LiteralPath "$task\software\Ketcher.url").LastWriteTimeUtc = [datetime]'2026-05-13T23:43:43Z'

# Each entry gets the security descriptor it had on the v1.1 disk, files and directories
# alike: owner, group and the volume root's explicit (not inherited) entries, written as
# given by SetFileSecurity; Set-Acl and icacls would add inherited ones.
Add-Type -Namespace V11 -Name Security -MemberDefinition @'
[DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
public static extern bool SetFileSecurityW(string path, int information, byte[] descriptor);
[DllImport("ntdll.dll")]
public static extern int RtlAdjustPrivilege(int privilege, bool enable, bool thread, out bool previous);
'@
$previous = $false
# SeRestorePrivilege, to give entries an owner other than the caller.
if ([V11.Security]::RtlAdjustPrivilege(18, $true, $false, [ref]$previous) -ne 0) {
    throw 'could not enable SeRestorePrivilege'
}
function Set-Descriptor([string]$Path, [string]$Sddl, [int]$Information = 7) {
    $descriptor = New-Object Security.AccessControl.RawSecurityDescriptor $Sddl
    $bytes = New-Object byte[] $descriptor.BinaryLength
    $descriptor.GetBinaryForm($bytes, 0)
    if (-not [V11.Security]::SetFileSecurityW($Path, $Information, $bytes)) {
        throw "SetFileSecurity failed on ${Path}: error $([Runtime.InteropServices.Marshal]::GetLastWin32Error())"
    }
}
$directory = 'D:(A;;FA;;;BA)(A;OICIIO;GA;;;BA)(A;;FA;;;SY)(A;OICIIO;GA;;;SY)' +
    '(A;;0x1301bf;;;AU)(A;OICIIO;SDGRGWGX;;;AU)(A;;0x1200a9;;;BU)(A;OICIIO;GRGX;;;BU)'
$agent = Split-Path $env:ALE_HOME -Leaf
$none = (Get-LocalUser -Name $agent).SID.AccountDomainSid.Value + '-513'  # the machine's "None"
Set-Descriptor 'E:\' "O:NSG:NS$directory"
Set-Descriptor 'E:\agenthle' "O:BAG:$none$directory"
foreach ($path in 'E:\agenthle\physical_sciences', 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction',
        $task, "$task\input", "$task\input\structure.svg", "$task\software", "$task\software\Ketcher.url") {
    Set-Descriptor $path "O:SYG:SY$directory"
}
# output/ inherits from 7yy as v1.1's did; its maker, the elevated runner, left it to Administrators.
New-Item -ItemType Directory -Path "$task\output" | Out-Null
Set-Descriptor "$task\output" 'O:BA' 1

# ---- Google Chrome, the default web browser of v1.1's image ----
# The v1.1 shortcut opened Ketcher in Chrome, its handler for http, https, .htm, .html and
# .pdf; Edge kept .svg.
# Google publishes only its current MSI, so the build installs a saved copy.
$msi = (Resolve-Path .\assets\softwares\google_chrome_157_0_8103_79\googlechromestandaloneenterprise64.msi).Path
$process = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart' -Wait -PassThru
if ($process.ExitCode -notin 0, 3010) { throw "Chrome installation exited $($process.ExitCode)" }
$chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) { throw "Chrome installation left no $chrome" }
Write-Output "Chrome $((Get-Item $chrome).VersionInfo.ProductVersion)"

# Chrome does not update itself, as the base keeps Edge.
$update = 'HKLM:\SOFTWARE\Policies\Google\Update'
New-Item $update -Force | Out-Null
New-ItemProperty $update -Name UpdateDefault -Value 0 -PropertyType DWord -Force | Out-Null
New-ItemProperty $update -Name AutoUpdateCheckPeriodMinutes -Value 0 -PropertyType DWord -Force | Out-Null
Get-ScheduledTask | Where-Object TaskName -match 'GoogleUpdater|GoogleUpdate' | Disable-ScheduledTask | Out-Null

# Windows applies this at every sign-in, for the agent account too.
$associations = "$env:SystemRoot\System32\DefaultAssociations.xml"
@'
<?xml version="1.0" encoding="UTF-8"?>
<DefaultAssociations>
  <Association Identifier="http" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier="https" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier=".htm" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier=".html" ProgId="ChromeHTML" ApplicationName="Google Chrome" />
  <Association Identifier=".pdf" ProgId="ChromePDF" ApplicationName="Google Chrome" />
  <Association Identifier=".svg" ProgId="MSEdgeHTM" ApplicationName="Microsoft Edge" />
</DefaultAssociations>
'@ | Set-Content -LiteralPath $associations -Encoding UTF8
$policy = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System'
New-Item $policy -Force | Out-Null
New-ItemProperty $policy -Name DefaultAssociationsConfiguration -Value $associations `
    -PropertyType String -Force | Out-Null

# v1.1's agent account had used Chrome before, so it opened straight to the page; without
# this marker Chrome would first show its first-run screens.
$userData = Join-Path $env:ALE_HOME 'AppData\Local\Google\Chrome\User Data'
New-Item -ItemType Directory -Path $userData -Force | Out-Null
New-Item -ItemType File -Path (Join-Path $userData 'First Run') -Force | Out-Null
