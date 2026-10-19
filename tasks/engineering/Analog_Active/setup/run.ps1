$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\engineering\Analog_Active\Analog_Active_v1'
$target = 'C:\Users\User\Analog_Active\Analog_Active_v1'
foreach ($path in @('input\circuit.asc', 'input\design_spec.txt', 'input\ltm4648_datasheet.pdf', 'software\LTspice.lnk')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
$ltspice = 'C:\Users\User\AppData\Local\Programs\ADI\LTspice\LTspice.exe'
if (-not (Test-Path -LiteralPath $ltspice)) { throw 'LTspice is missing from the shared Windows image' }
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$target\software\LTspice.lnk")
$shortcut.TargetPath = $ltspice
$shortcut.WorkingDirectory = Split-Path -Parent $ltspice
$shortcut.Save()
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
