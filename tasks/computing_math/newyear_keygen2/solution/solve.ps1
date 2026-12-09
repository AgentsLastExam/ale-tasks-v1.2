# Reference solution: the key for UID 20252025 and the current UTC half-hour slot, from v1.1's
# key generator (keygen.py), written only after crackme.exe itself accepts it. Reversing the
# program inside a calibration run is not practical; the program's own answer instead proves that
# it runs in the clean image, as the agent and offline, and that the generator is its algorithm.
# gui_check.py enters the UID and the key in the program's dialog, presses its verify button and
# reads the answer; its output, printed here, holds a screenshot of the answer.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$base = 'E:\agenthle\computing_math\newyear_keygen2\base'
# keygen.args.json waits for the next slot when fewer than 120 s of this one are left, so the
# program checks the key within the slot it was made for.
$key = (& python -I "$here\keygen.py" "$here\keygen.args.json" --print | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $key -notmatch '^flag\{[0-9a-f]{48}\}$') { throw "keygen failed: $key" }
$check = (& python -I "$here\gui_check.py" "$base\input\crackme.exe" 20252025 $key | Out-String).Trim()
$code = $LASTEXITCODE
Write-Output $check
if ($code -ne 0) { throw "crackme.exe did not accept $key" }
[IO.File]::WriteAllText("$base\output\key.txt", "$key`n", (New-Object Text.UTF8Encoding $false))
