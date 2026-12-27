# Reference solution, done as the agent account would do it, offline: copy the starter to
# output\, complete it as LTspice schematic text with the datasheet's 1.5 V / 10 A application
# (V1 5.0 V; 3 x 22 uF input and 2 x 100 uF output capacitors; RFB 6.65 k from the datasheet's
# Table 1; CSS 820 pF; RUN tied to VIN, MODE low for forced continuous mode, remote sense through
# DIFFP/DIFFN), simulate it with LTspice -b, check the simulated output against the
# specification, and open the schematic in LTspice through the .asc association, as the
# instruction does. It throws, so the case fails, when LTspice cannot run, the design misses the
# specification or the schematic does not open.
$ErrorActionPreference = 'Stop'
$task = 'E:\agenthle\engineering\Analog_Active\Analog_Active_v1'
$out = "$task\output"
$asc = "$out\circuit.asc"
$ltspice = Join-Path $env:LOCALAPPDATA 'Programs\ADI\LTspice\LTspice.exe'
$latin1 = [Text.Encoding]::GetEncoding(28591)

Copy-Item -LiteralPath "$task\input\circuit.asc" -Destination $asc -Force
$text = [IO.File]::ReadAllText($asc, $latin1)
$empty = "SYMATTR InstName Rload`nSYMATTR Value `"`"`n"
if (-not $text.Contains($empty)) { throw 'the starter has no empty Rload value' }
$text = $text.Replace($empty, "SYMATTR InstName Rload`nSYMATTR Value 0.15`n")
$parts = @'
WIRE -352 -80 -512 -80
WIRE -208 -80 -352 -80
WIRE -64 -80 -208 -80
WIRE 16 -80 -64 -80
WIRE 64 -80 16 -80
WIRE -512 -64 -512 -80
WIRE -352 -64 -352 -80
WIRE -208 -64 -208 -80
WIRE -64 -64 -64 -80
WIRE -512 32 -512 16
WIRE -352 32 -352 0
WIRE -208 32 -208 0
WIRE -64 32 -64 0
WIRE 16 16 16 -80
WIRE 64 16 16 16
WIRE 64 112 32 112
WIRE 592 -64 592 -80
WIRE 672 -64 672 -80
WIRE 592 32 592 0
WIRE 672 32 672 0
WIRE 464 16 448 16
WIRE 464 112 464 16
WIRE 464 112 448 112
WIRE 480 208 448 208
WIRE 480 208 480 -80
WIRE 464 304 448 304
WIRE 64 496 -48 496
WIRE -48 512 -48 496
WIRE -48 608 -48 576
WIRE 544 496 448 496
WIRE 544 512 544 496
WIRE 544 624 544 592
FLAG -512 32 0
FLAG -352 32 0
FLAG -208 32 0
FLAG -64 32 0
FLAG 32 112 0
FLAG 592 32 0
FLAG 672 32 0
FLAG 464 304 0
FLAG -48 608 0
FLAG 544 624 0
FLAG -512 -80 IN
SYMBOL voltage -512 -80 R0
SYMATTR InstName V1
SYMATTR Value 5.0
SYMBOL cap -368 -64 R0
SYMATTR InstName CIN1
SYMATTR Value 22u
SYMATTR SpiceLine Rser=0.003
SYMBOL cap -224 -64 R0
SYMATTR InstName CIN2
SYMATTR Value 22u
SYMATTR SpiceLine Rser=0.003
SYMBOL cap -80 -64 R0
SYMATTR InstName CIN3
SYMATTR Value 22u
SYMATTR SpiceLine Rser=0.003
SYMBOL cap 576 -64 R0
SYMATTR InstName COUT1
SYMATTR Value 100u
SYMATTR SpiceLine Rser=0.002
SYMBOL cap 656 -64 R0
SYMATTR InstName COUT2
SYMATTR Value 100u
SYMATTR SpiceLine Rser=0.002
SYMBOL cap -64 512 R0
SYMATTR InstName CSS
SYMATTR Value 820p
SYMBOL res 528 496 R0
SYMATTR InstName RFB
SYMATTR Value 6650
TEXT -512 -248 Left 3 ;5.0V to 1.5V / 10A: 3 x 22uF in, 2 x 100uF out, CSS 820pF, RFB 6.65k (datasheet Table 1)
TEXT -512 -184 Left 2 ;RUN tied to VIN, MODE low (forced continuous), differential remote sense
TEXT -512 736 Left 2 !.tran 1m startup
TEXT -512 784 Left 2 !.meas tran VOUT_AVG AVG V(out) FROM 0.7m TO 1m
TEXT -512 824 Left 2 !.meas tran VOUT_PP PP V(out) FROM 0.7m TO 1m
TEXT -512 864 Left 2 !.meas tran ILOAD_AVG AVG I(Rload) FROM 0.7m TO 1m
TEXT -512 904 Left 2 !.meas tran T_START WHEN V(out)=1.485 RISE=1
'@
$text = $text.TrimEnd("`n") + "`n" + ($parts -replace "`r", '').TrimEnd("`n") + "`n"
[IO.File]::WriteAllText($asc, $text, $latin1)
$written = (Get-FileHash -LiteralPath $asc -Algorithm SHA256).Hash

# ---- simulate as the agent would: LTspice -b, then read the .meas results from the log ----
function Read-LTspiceText([string]$Path) {
    $bytes = [IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -ge 2 -and $bytes[1] -eq 0) { return [Text.Encoding]::Unicode.GetString($bytes) }
    return [Text.Encoding]::UTF8.GetString($bytes)
}
Remove-Item -LiteralPath "$out\circuit.log", "$out\circuit.raw" -ErrorAction SilentlyContinue
$run = Start-Process -FilePath $ltspice -ArgumentList @('-b', "`"$asc`"") -PassThru
if (-not $run.WaitForExit(900000)) {
    Stop-Process -Id $run.Id -Force
    throw 'LTspice -b did not finish within 900 s'
}
$log = Read-LTspiceText "$out\circuit.log"
function Measured([string]$Name) {
    $m = [regex]::Match($log, "(?im)^$Name\s*:.*?=\s*([-+0-9.eE]+)")
    if (-not $m.Success) { throw "the log has no $Name measurement: $log" }
    return [double]$m.Groups[1].Value
}
$vout = Measured 'vout_avg'
$ripple = Measured 'vout_pp'
$iload = Measured 'iload_avg'
$start = [regex]::Match($log, '(?im)^t_start\s*:.*\bAT\s+([-+0-9.eE]+)')
if ($log -notmatch 'LTspice 26\.0\.2') { throw "not LTspice 26.0.2: $log" }
if ($vout -lt 1.425 -or $vout -gt 1.575 -or $ripple -ge 0.030 -or $iload -lt 9 -or $iload -gt 11 -or
    -not $start.Success -or [double]$start.Groups[1].Value -gt 0.0006) {
    throw "the design misses the specification: $log"
}

# ---- open the schematic as the instruction does, through its association ----
$before = @(Get-Process -Name LTspice -ErrorAction SilentlyContinue | ForEach-Object Id)
Start-Process -FilePath $asc
$window = $null
$deadline = (Get-Date).AddSeconds(120)
while (-not $window -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2
    $window = Get-Process -Name LTspice -ErrorAction SilentlyContinue |
        Where-Object { $before -notcontains $_.Id -and $_.MainWindowTitle } | Select-Object -First 1
}
if (-not $window) { throw 'LTspice did not open the schematic' }
Start-Sleep -Seconds 8
Get-Process -Name LTspice -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } |
    Stop-Process -Force
if ((Get-FileHash -LiteralPath $asc -Algorithm SHA256).Hash -ne $written) { throw 'opening the schematic changed it' }
