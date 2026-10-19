$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\engineering\pcb_layout_kicad_1\base'
$target = 'C:\Users\User\pcb_layout_kicad_1\base'
foreach ($path in @('input\mini_encabulator.kicad_sch', 'software\OpenKiCad.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
$cli = 'C:\Users\User\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe'
if (-not (Test-Path -LiteralPath $cli)) { throw 'Missing v1.1 KiCad 10 installation' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
