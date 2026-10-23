$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$target = 'C:\Users\User\Analog_Active\Analog_Active_v1'
foreach ($path in @('input\circuit.asc', 'input\design_spec.txt', 'input\ltm4648_datasheet.pdf', 'software\LTspice.lnk')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target, "$target\input", "$target\software" -Force | Out-Null
Get-ChildItem -LiteralPath "$source\input" -Force | Copy-Item -Destination "$target\input" -Recurse -Force
Get-ChildItem -LiteralPath "$source\software" -Force | Copy-Item -Destination "$target\software" -Recurse -Force
$ltspice = 'C:\Users\User\AppData\Local\Programs\ADI\LTspice\LTspice.exe'
if (-not (Test-Path -LiteralPath $ltspice)) { throw 'LTspice is missing from the shared Windows image' }
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$target\software\LTspice.lnk")
$shortcut.TargetPath = $ltspice
$shortcut.WorkingDirectory = Split-Path -Parent $ltspice
$shortcut.Save()
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
