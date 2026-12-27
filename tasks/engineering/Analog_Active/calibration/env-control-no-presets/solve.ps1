# Control for the LTspice.ini preset, run as the agent: it shows that each preset key is needed.
# Each variant is the image's preset with one key removed or changed.
# A: without CaptureAnalytics=false, LTspice -b on the reference schematic must still be running
#    after 120 s (the usage-analytics consent prompt blocks it).
# B: with LastWebUpdateQuery at v1.1's value (2026-03-31), opening the schematic must show a
#    second LTspice window beside the schematic (the Sync Release prompt).
# D: without LastRunVersion and HighestRunVersion, opening it must show the Tool Change Log.
# C: with the image's preset restored, LTspice -b must finish and write circuit.raw.
# Only when A, B, D and C all hold is the reference schematic written as the deliverable, so the
# reward is 1 exactly when the control shows what the presets prevent. A comment line in
# circuit.asc records what was seen; a failed control leaves the starter, which earns 0.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$task = 'E:\agenthle\engineering\Analog_Active\Analog_Active_v1'
$out = "$task\output"
$ltspice = Join-Path $env:LOCALAPPDATA 'Programs\ADI\LTspice\LTspice.exe'
$ini = Join-Path $env:APPDATA 'LTspice.ini'
$work = Join-Path $env:TEMP 'ale-env-control'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$preset = [IO.File]::ReadAllBytes($ini)
$notes = [ordered]@{ preset = [Text.Encoding]::ASCII.GetString($preset) }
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
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Batch([string]$Dir, [int]$Seconds) {
    Copy-Item -LiteralPath "$here\assets\circuit.asc" -Destination "$Dir\circuit.asc" -Force
    Remove-Item -LiteralPath "$Dir\circuit.raw", "$Dir\circuit.log" -ErrorAction SilentlyContinue
    $p = Start-Process -FilePath $ltspice -ArgumentList @('-b', "`"$Dir\circuit.asc`"") -PassThru
    $done = $p.WaitForExit($Seconds * 1000)
    $windows = @([TopWindows]::Of([uint32]$p.Id) | Where-Object { $_ })
    if (-not $done) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
    return [ordered]@{ finished = $done; raw = (Test-Path "$Dir\circuit.raw"); windows = $windows }
}

function Gui([string]$Dir) {
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    Copy-Item -LiteralPath "$here\assets\circuit.asc" -Destination "$Dir\circuit.asc" -Force
    $gui = Start-Process -FilePath $ltspice -ArgumentList @("`"$Dir\circuit.asc`"") -PassThru
    Start-Sleep -Seconds 45
    $found = @([TopWindows]::Of([uint32]$gui.Id) | Where-Object { $_ })
    Stop-Process -Id $gui.Id -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    return $found
}

try {
    # ---- A: no CaptureAnalytics ----
    New-Item -ItemType Directory -Force -Path "$work\a" | Out-Null
    $keep = "LastRunVersion=26.0.2`r`nHighestRunVersion=26.0.2`r`n"
    [IO.File]::WriteAllText($ini, "[Options]`r`nLastWebUpdateQuery=4102444800`r`n$keep")
    $a = Batch "$work\a" 120
    $notes['A_no_capture_analytics'] = $a

    # ---- B: v1.1's stale LastWebUpdateQuery ----
    [IO.File]::WriteAllText($ini, "[Options]`r`nCaptureAnalytics=false`r`nLastWebUpdateQuery=1774945689`r`n$keep")
    $windows = Gui "$work\b"
    $notes['B_stale_web_update_query'] = [ordered]@{ windows = $windows }

    # ---- D: no LastRunVersion / HighestRunVersion ----
    [IO.File]::WriteAllText($ini, "[Options]`r`nCaptureAnalytics=false`r`nLastWebUpdateQuery=4102444800`r`n")
    $changelog = Gui "$work\d"
    $notes['D_no_run_version'] = [ordered]@{ windows = $changelog }
} finally {
    Get-Process -Name LTspice -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    [IO.File]::WriteAllBytes($ini, $preset)
}

# ---- C: the preset ----
New-Item -ItemType Directory -Force -Path "$work\c" | Out-Null
$c = Batch "$work\c" 600
$notes['C_preset'] = $c

$ok = (-not $a.finished) -and (-not $a.raw) -and $windows.Count -ge 2 -and
    @($windows | Where-Object { $_ -match 'Change Log' }).Count -eq 0 -and
    @($changelog | Where-Object { $_ -match 'Change Log' }).Count -eq 1 -and $c.finished -and $c.raw
$notes['control_shows_presets_needed'] = $ok
$line = ($notes | ConvertTo-Json -Depth 6 -Compress) -replace '[\r\n]+', ' '
$latin1 = [Text.Encoding]::GetEncoding(28591)
$source = if ($ok) { "$here\assets\circuit.asc" } else { "$task\input\circuit.asc" }
$text = [IO.File]::ReadAllText($source, $latin1).TrimEnd("`n") + "`nTEXT -512 1100 Left 2 ;env-control $line`n"
[IO.File]::WriteAllText("$out\circuit.asc", $text, $latin1)
