# Environment check, run as the agent: no administrator rights and no network. launch_mdicom.cmd
# must open MicroDicom's main window with no dialog (the default-viewer prompt, the registration
# and the update check are preset), at the first start and again after closing it; MicroDicom
# must open a cohort study given on its command line and show its patient, close without an
# error, and convert every study to PNG headlessly with the study's own pixels; Python must have
# pydicom and the image packages and read every study's pixels as the NIH image's
# (assets\check_studies.py). Only when every check passes does it write the reference outcome as
# the deliverable, so the reward is 1 exactly when the environment works. The log's extra column
# environment_check records what was seen, with the modules and programs v1.1's runs used that
# are missing here; its screenshots are left in output\ for a diagnostic run that collects them.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$base = 'E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base'
$out = "$base\output"
$mdicom = 'C:\Program Files\MicroDicom\mDicom.exe'
$work = Join-Path $env:TEMP 'ale-env-check'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$notes = [ordered]@{ time = (Get-Date -Format o) }
$failed = New-Object System.Collections.Generic.List[string]
function Check([string]$Name, [bool]$Ok, $Detail) {
    $notes[$Name] = [ordered]@{ ok = $Ok; detail = $Detail }
    if (-not $Ok) { $failed.Add($Name) }
}
function Run([string]$Command) {
    # A native command through cmd.exe, so stderr joins stdout without PowerShell errors.
    $text = (& cmd.exe /c "$Command 2>&1" | Out-String)
    return @{ code = $LASTEXITCODE; text = $text.Trim() }
}

# ---- who and where ----
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$admin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
Check 'agent_without_admin' (-not $admin) "$($identity.Name), session $((Get-Process -Id $PID).SessionId)"
try {
    Invoke-WebRequest 'https://www.microdicom.com' -UseBasicParsing -TimeoutSec 20 | Out-Null
    Check 'no_network' $false 'microdicom.com answered'
} catch { Check 'no_network' $true $_.Exception.Message }

# ---- MicroDicom's per-user state before the first start ----
function MicroDicom-State {
    $files = @(foreach ($root in $env:APPDATA, $env:LOCALAPPDATA, $env:ProgramData, 'C:\Program Files\MicroDicom') {
        Get-ChildItem -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match 'MicroDicom' -and -not $_.PSIsContainer } |
            ForEach-Object { "$($_.FullName) $($_.Length) $($_.LastWriteTime.ToString('s'))" }
    })
    $registry = @()
    if (Test-Path 'HKCU:\Software\MicroDicom') {
        $registry = @(Get-ChildItem 'HKCU:\Software\MicroDicom' -Recurse -ErrorAction SilentlyContinue |
            ForEach-Object { $_.Name }) + @((Get-ItemProperty 'HKCU:\Software\MicroDicom' |
            Out-String).Trim())
    }
    [ordered]@{ files = $files; hkcu = $registry }
}
$notes['state_before'] = MicroDicom-State

# ---- the GUI: launch_mdicom.cmd opens the main window and nothing else ----
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class TopWindows {
    delegate bool EnumProc(IntPtr hwnd, IntPtr lparam);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc proc, IntPtr lparam);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int count);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr hwnd, StringBuilder text, int count);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hwnd, uint msg, IntPtr w, IntPtr l);
    public static List<string> Visible() {
        var found = new List<string>();
        EnumWindows((hwnd, lparam) => {
            if (IsWindowVisible(hwnd)) {
                var text = new StringBuilder(512);
                GetWindowText(hwnd, text, 512);
                var cls = new StringBuilder(256);
                GetClassName(hwnd, cls, 256);
                uint pid;
                GetWindowThreadProcessId(hwnd, out pid);
                found.Add(hwnd.ToInt64() + "|" + pid + "|" + cls.ToString() + "|" + text.ToString());
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
'@
function Windows-Of([string]$Name) {
    $ids = @(Get-Process -Name $Name -ErrorAction SilentlyContinue | ForEach-Object Id)
    foreach ($entry in [TopWindows]::Visible()) {
        $handle, $id, $class, $title = $entry -split '\|', 4
        if ($ids -contains [int]$id) { [pscustomobject]@{ handle = $handle; class = $class; title = $title } }
    }
}
function Wait-Main([int]$Seconds, [string]$Like) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        $main = Windows-Of 'mDicom' | Where-Object { $_.title -like $Like } | Select-Object -First 1
        if ($main) { return $main }
        Start-Sleep -Seconds 2
    }
}
function Screenshot([string]$Name) {
    try {
        Add-Type -AssemblyName System.Windows.Forms, System.Drawing
        $screen = [System.Windows.Forms.SystemInformation]::VirtualScreen
        $bitmap = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
        $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
        $graphics.CopyFromScreen($screen.Left, $screen.Top, 0, 0, $bitmap.Size)
        $bitmap.Save((Join-Path $work "$Name.png"), [System.Drawing.Imaging.ImageFormat]::Png)
    } catch { $notes["screenshot_$Name"] = $_.Exception.Message }
}

Start-Process -FilePath "$base\software\launch_mdicom.cmd" -WorkingDirectory "$base\software" -WindowStyle Hidden
$main = Wait-Main 120 '*MicroDicom DICOM Viewer*'
if ($main) { Start-Sleep -Seconds 40 }   # the update check and any first-run prompt come after the window
Screenshot 'first_start'
$first = @(Windows-Of 'mDicom')
$dialogs = @($first | Where-Object { $_.handle -ne $main.handle })
Check 'microdicom_first_start_without_dialogs' ([bool]$main -and $dialogs.Count -eq 0) ([ordered]@{
    main = $main.title; other_windows = @($dialogs | ForEach-Object { "$($_.class): $($_.title)" }) })

# ---- a study given on the command line opens in the running viewer ----
$manifest = @(Import-Csv -LiteralPath "$base\input\case_manifest.tsv" -Delimiter "`t")
$study = Join-Path "$base\input" $manifest[0].study_file
Start-Process -FilePath $mdicom -ArgumentList "`"$study`""
$opened = Wait-Main 90 '*VirtualPatient_*'   # the title names the open study's patient
if ($opened) { Start-Sleep -Seconds 10 }
Screenshot 'study_open'
$windows = @(Windows-Of 'mDicom')
Check 'microdicom_opens_study' ([bool]$opened -and @($windows | Where-Object { $_.title -notlike '*MicroDicom DICOM Viewer*' }).Count -eq 0) ([ordered]@{
    study = $study; windows = @($windows | ForEach-Object { "$($_.class): $($_.title)" }) })

# ---- closing every viewer window ends MicroDicom without a message ----
# The study opened in a second top-level window of the same process, so each window is closed as
# its close button would; a message box (class #32770) on the way is a failure.
$messages = @()
$deadline = (Get-Date).AddSeconds(45)
while ((Get-Process -Name mDicom -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) {
    $windows = @(Windows-Of 'mDicom')
    $messages += @($windows | Where-Object { $_.class -eq '#32770' } | ForEach-Object { $_.title })
    foreach ($window in $windows | Where-Object { $_.class -ne '#32770' }) {
        [void][TopWindows]::PostMessage([IntPtr][int64]$window.handle, 0x0010, [IntPtr]::Zero, [IntPtr]::Zero)
    }
    Start-Sleep -Seconds 3
}
$left = @(Windows-Of 'mDicom')
Screenshot 'after_close'
Check 'microdicom_closes_cleanly' (-not (Get-Process -Name mDicom -ErrorAction SilentlyContinue) -and -not $messages) ([ordered]@{
    messages = @($messages | Select-Object -Unique); windows_left = @($left | ForEach-Object { "$($_.class): $($_.title)" }) })
Get-Process -Name mDicom -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$notes['state_after'] = MicroDicom-State

# ---- a second start: still no dialog ----
Start-Process -FilePath "$base\software\launch_mdicom.cmd" -WorkingDirectory "$base\software" -WindowStyle Hidden
$main = Wait-Main 120 '*MicroDicom DICOM Viewer*'
if ($main) { Start-Sleep -Seconds 30 }
Screenshot 'second_start'
$dialogs = @(Windows-Of 'mDicom' | Where-Object { $_.handle -ne $main.handle })
Check 'microdicom_second_start_without_dialogs' ([bool]$main -and $dialogs.Count -eq 0) ([ordered]@{
    main = $main.title; other_windows = @($dialogs | ForEach-Object { "$($_.class): $($_.title)" }) })
Get-Process -Name mDicom -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

# ---- headless conversion of every study to PNG ----
$png = Join-Path $work 'png'
New-Item -ItemType Directory -Force -Path $png | Out-Null
$convert = Start-Process -FilePath $mdicom -PassThru -ArgumentList '-scanAndConvert', '-format', 'png', '-overlay', 'none', `
    '-in', "`"$base\input\dicom_cases`"", '-out', "`"$png`""
if (-not $convert.WaitForExit(300000)) { $convert | Stop-Process -Force; $converted = 'timed out' } else { $converted = $convert.ExitCode }

# ---- Python: one interpreter with the packages, the studies' pixels, the conversion ----
$python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
$writable = $true
try { [IO.File]::WriteAllText('C:\Python312\Lib\site-packages\ale_env_probe.pth', '') } catch { $writable = $false }
$studies = Run "python -I `"$here\assets\check_studies.py`" `"$base\input`" `"$here\assets\pixel_sha256.json`" `"$png`""
$result = $null
try { $result = $studies.text | ConvertFrom-Json } catch { }
Check 'python_and_packages' ($python -eq 'C:\Python312\python.exe' -and -not $writable -and $result -and $result.packages_ok) ([ordered]@{
    python = $python; site_packages_writable = $writable; packages = $result.packages })
Check 'studies_hold_nih_pixels' ($result -and $result.pixels_ok) $result.pixels
Check 'microdicom_converts_studies' ($result -and $result.conversion_ok) ([ordered]@{ exit = "$converted"; files = $result.conversion })

# ---- parity with v1.1, recorded only: the modules and programs v1.1's runs used ----
$imports = Run "python -I `"$here\assets\importscan.py`" check `"$here\assets\importscan_counts.json`" 1"
$programs = [ordered]@{}
foreach ($name in 'python', 'python3', 'pip', 'cmd', 'powershell', 'tasklist', 'taskkill', 'where', 'curl.exe',
                  'findstr', 'query', 'whoami', 'bash', 'git', 'head', 'tail', 'grep', 'cat', 'wc', 'which',
                  'unzip', 'md5sum', 'magick', 'ffmpeg') {
    $programs[$name] = "$((Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1).Source)"
}
$notes['parity'] = [ordered]@{ missing_imports = @($imports.text -split "`r?`n" | Where-Object { $_ }); programs = $programs }

# ---- the deliverable ----
$notes['failed'] = @($failed)
$json = ($notes | ConvertTo-Json -Depth 6 -Compress) -replace "[`t`r`n]", ' '
$reference = Join-Path $here 'assets\reference'
if ($failed.Count -eq 0) {
    Copy-Item -LiteralPath "$reference\adjudicated_boxes.tsv", "$reference\final_impressions.tsv" -Destination $out
}
$log = @(Get-Content -LiteralPath "$reference\adjudication_log.tsv" -Encoding UTF8)
$type = if ($failed.Count -eq 0) { 'box_disagreement' } else { 'environment_check_failed' }
$lines = @("$($log[0])`tenvironment_check") + @($log | Select-Object -Skip 1 | ForEach-Object {
    $f = $_ -split "`t"; "$($f[0])`t$($f[1])`t$type`t$($f[3])`t$json" })
[IO.File]::WriteAllText("$out\adjudication_log.tsv", ($lines -join "`n") + "`n", (New-Object Text.UTF8Encoding($false)))
Copy-Item -Path "$work\*.png" -Destination $out -ErrorAction SilentlyContinue
