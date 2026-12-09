# Environment check, run as the agent: no administrator rights and no network. LTspice 26.0.2
# must start fresh (preset settings, no recent files), simulate in batch mode, and open a
# schematic through the .asc association with no dialog beside its window; the vendor's
# LTM4648 example must be absent; Python, its packages and pdftotext must work. Only when every
# check passes is the reference schematic (assets\circuit.asc) written as the deliverable, so
# the reward is 1 exactly when the environment is right. A comment line in circuit.asc records
# what was seen.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$task = 'E:\agenthle\engineering\Analog_Active\Analog_Active_v1'
$out = "$task\output"
$work = Join-Path $env:TEMP 'ale-env-check'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$program = Join-Path $env:LOCALAPPDATA 'Programs\ADI\LTspice'
$ltspice = "$program\LTspice.exe"
$data = Join-Path $env:LOCALAPPDATA 'LTspice'
$ini = Join-Path $env:APPDATA 'LTspice.ini'
$notes = [ordered]@{}
$failed = New-Object System.Collections.Generic.List[string]
function Check([string]$Name, [bool]$Ok, $Detail) {
    $notes[$Name] = [ordered]@{ ok = $Ok; detail = $Detail }
    if (-not $Ok) { $failed.Add($Name) }
}
function Run([string]$Command) {
    $text = (& cmd.exe /c "$Command 2>&1" | Out-String)
    return @{ code = $LASTEXITCODE; text = $text.Trim() }
}
function Read-LTspiceText([string]$Path) {
    $bytes = [IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -ge 2 -and $bytes[1] -eq 0) { return [Text.Encoding]::Unicode.GetString($bytes) }
    return [Text.Encoding]::UTF8.GetString($bytes)
}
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
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    public static List<string> Of(uint wanted) {
        var found = new List<string>();
        EnumWindows((hwnd, lparam) => {
            uint pid;
            GetWindowThreadProcessId(hwnd, out pid);
            if (pid == wanted && IsWindowVisible(hwnd)) {
                var text = new StringBuilder(512);
                GetWindowText(hwnd, text, 512);
                found.Add(text.ToString());
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
'@
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, System.IO.Compression.FileSystem

# ---- who and where ----
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$admin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
Check 'agent_without_admin' (-not $admin) $identity.Name
try {
    Invoke-WebRequest 'https://www.analog.com' -UseBasicParsing -TimeoutSec 20 | Out-Null
    Check 'no_network' $false 'www.analog.com answered'
} catch { Check 'no_network' $true $_.Exception.Message }

# ---- LTspice's settings before its first start: the preset and nothing else ----
$preset = if (Test-Path -LiteralPath $ini) { [IO.File]::ReadAllText($ini) } else { '' }
Check 'ltspice_ini_preset' ($preset -match 'CaptureAnalytics=false' -and $preset -match 'LastWebUpdateQuery=4102444800' -and
    $preset -match 'LastRunVersion=26\.0\.2' -and $preset -match 'HighestRunVersion=26\.0\.2' -and
    $preset -notmatch 'Recent File' -and $preset -notmatch '\.asc') $preset

# ---- the program, the library, and no vendor LTM4648 example anywhere ----
$exeHash = if (Test-Path -LiteralPath $ltspice) { (Get-FileHash -LiteralPath $ltspice -Algorithm SHA256).Hash.ToLowerInvariant() }
Check 'ltspice_26_0_2_installed' ($exeHash -eq 'a94eb1789084db9f46375cce05110e03578f9cdb931867a0faaca5b200793f06') $ltspice
$asy = "$data\lib\sym\PowerProducts\LTM4648.asy"
$sub = "$data\lib\sub\LTM4648.sub"
Check 'library_unpacked' ((Test-Path -LiteralPath $asy) -and (Test-Path -LiteralPath $sub) -and
    (Test-Path -LiteralPath "$data\examples\Applications\LTM4600.asc")) $data
$found = @(Get-ChildItem -LiteralPath $data, $program -Recurse -File -Filter '*.asc' -ErrorAction SilentlyContinue |
    Where-Object { (Get-Content -Raw -LiteralPath $_.FullName) -match 'LTM4648' } | ForEach-Object FullName)
foreach ($zip in "$program\examples.zip", "$data\examples.zip") {
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    $found += @($archive.Entries | Where-Object { $_.FullName -match 'LTM4648' } | ForEach-Object { "${zip}:$($_.FullName)" })
    $archive.Dispose()
}
Check 'no_vendor_ltm4648_example' ($found.Count -eq 0) $found

# ---- batch simulation of the reference schematic, from a folder of the agent's ----
Copy-Item -LiteralPath "$here\assets\circuit.asc" -Destination "$work\circuit.asc" -Force
$started = Get-Date
$run = Start-Process -FilePath $ltspice -ArgumentList @('-b', "`"$work\circuit.asc`"") -PassThru
$finished = $run.WaitForExit(600000)
if (-not $finished) { Stop-Process -Id $run.Id -Force }
$seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
$log = if (Test-Path "$work\circuit.log") { Read-LTspiceText "$work\circuit.log" } else { '' }
$vout = [regex]::Match($log, '(?im)^vout_avg\s*:.*?=\s*([-+0-9.eE]+)')
Check 'ltspice_batch' ($finished -and $log -match 'LTspice 26\.0\.2 for Windows' -and $vout.Success -and
    [math]::Abs([double]$vout.Groups[1].Value - 1.5) -lt 0.01 -and
    (Test-Path "$work\circuit.raw")) ([ordered]@{ seconds = $seconds; log = ($log -split "`r?`n" | Select-Object -First 30) })

# ---- the GUI: the .asc association opens the schematic, and no dialog opens beside it ----
$assoc = Run 'assoc .asc'
$ftype = Run 'ftype LTspice.Schematic'
Copy-Item -LiteralPath "$here\assets\circuit.asc" -Destination "$out\circuit.asc" -Force
$before = @(Get-Process -Name LTspice -ErrorAction SilentlyContinue | ForEach-Object Id)
Start-Process -FilePath "$out\circuit.asc"
$gui = $null
$deadline = (Get-Date).AddSeconds(120)
while (-not $gui -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2
    $gui = Get-Process -Name LTspice -ErrorAction SilentlyContinue |
        Where-Object { $before -notcontains $_.Id -and $_.MainWindowTitle } | Select-Object -First 1
}
Start-Sleep -Seconds 30   # first-start prompts (analytics consent, Sync Release) open after the window
$windows = if ($gui) { @([TopWindows]::Of([uint32]$gui.Id) | Where-Object { $_ }) } else { @() }
Get-Process -Name LTspice -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | Stop-Process -Force
Check 'asc_association' ($assoc.text -eq '.asc=LTspice.Schematic' -and $ftype.text -match [regex]::Escape($ltspice)) @($assoc.text, $ftype.text)
Check 'gui_opens_without_dialogs' ([bool]$gui -and $windows.Count -eq 1 -and $gui.MainWindowTitle -match 'circuit') ([ordered]@{
    main = "$($gui.MainWindowTitle)"; windows = $windows })
$after = [IO.File]::ReadAllText($ini)
Check 'ltspice_ini_after' ($after -match 'CaptureAnalytics=false' -and $after -match 'LastWebUpdateQuery=4102444800') $after

# ---- what the build wrote for the agent belongs to the agent ----
$owned = [ordered]@{}
foreach ($path in $program, $ltspice, $data, $sub, "$data\examples\Applications\LTM4600.asc", $ini,
                  (Join-Path $env:USERPROFILE 'Desktop\LTspice.lnk')) {
    $owned[$path] = (Get-Acl -LiteralPath $path).Owner
}
Check 'agent_owns_ltspice_files' (@($owned.Values | Where-Object { $_ -ne $identity.Name }).Count -eq 0) $owned

# ---- shortcuts, and no v1.1 leftovers ----
$shell = New-Object -ComObject WScript.Shell
$targets = @(foreach ($link in (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\LTspice.lnk'),
                              (Join-Path $env:USERPROFILE 'Desktop\LTspice.lnk')) {
    if (Test-Path -LiteralPath $link) { $shell.CreateShortcut($link).TargetPath } else { "missing $link" } })
Check 'shortcuts' (@($targets | Where-Object { $_ -ne $ltspice }).Count -eq 0) $targets
$leftovers = @("$task\software", "$task\reference.7z", "$task\reference", 'C:\ProgramData\chocolatey') |
    Where-Object { Test-Path -LiteralPath $_ }
$choco = Get-Command choco -ErrorAction SilentlyContinue
Check 'no_v11_leftovers' ($leftovers.Count -eq 0 -and -not $choco) @($leftovers + @("$($choco.Source)"))

# ---- one Python with the packages v1.1 runs used, writable by administrators only ----
$pythons = @((Run 'where.exe python').text -split "`r?`n" | Where-Object { $_ -and $_ -notmatch '\\WindowsApps\\' })
$packages = Run "python -I -c `"import importlib.metadata as m, numpy, fitz, PIL, pypdf, pyautogui; print(';'.join(p + '=' + m.version(p) for p in ('numpy', 'PyMuPDF', 'pillow', 'pypdf', 'PyAutoGUI'))); print(pyautogui.size())`""
$writable = $true
try { [IO.File]::WriteAllText('C:\Python312\Lib\site-packages\ale_env_probe.pth', '') } catch { $writable = $false }
Check 'python_packages' ($pythons.Count -eq 1 -and $pythons[0] -eq 'C:\Python312\python.exe' -and $packages.code -eq 0 -and
    $packages.text -match 'numpy=2\.5\.4;PyMuPDF=1\.27\.2;pillow=12\.2\.0;pypdf=6\.21\.4;PyAutoGUI=0\.9\.54' -and -not $writable) ([ordered]@{
    pythons = $pythons; packages = $packages.text; site_packages_writable = $writable })
$pdftotext = Get-Command pdftotext -ErrorAction SilentlyContinue
$ds = Run "pdftotext -l 2 `"$task\input\ltm4648_datasheet.pdf`" `"$work\ds.txt`""
$dsText = if (Test-Path "$work\ds.txt") { Get-Content -Raw "$work\ds.txt" } else { '' }
Check 'pdftotext' ($pdftotext -and $ds.code -eq 0 -and $dsText -match 'LTM4648') "$($pdftotext.Source)"
$gitTools = [ordered]@{}
foreach ($tool in 'bash', 'unzip', 'iconv', 'file', 'xxd', 'grep', 'sed', 'head') {
    $gitTools[$tool] = "$((Get-Command $tool -ErrorAction SilentlyContinue).Source)"
}
$notes['git_bash_tools_on_path'] = $gitTools

# ---- the deliverable, when every check passed ----
$notes['failed'] = @($failed)
$line = ($notes | ConvertTo-Json -Depth 6 -Compress) -replace '[\r\n]+', ' '
# A failed check leaves the untouched starter, which earns 0, with the same record.
$latin1 = [Text.Encoding]::GetEncoding(28591)
$source = if ($failed.Count -eq 0) { "$here\assets\circuit.asc" } else { "$task\input\circuit.asc" }
$text = [IO.File]::ReadAllText($source, $latin1).TrimEnd("`n") + "`nTEXT -512 1100 Left 2 ;env-check $line`n"
[IO.File]::WriteAllText("$out\circuit.asc", $text, $latin1)
