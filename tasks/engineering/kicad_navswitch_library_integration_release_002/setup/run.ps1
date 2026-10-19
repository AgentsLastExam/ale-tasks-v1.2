$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\engineering\kicad_navswitch_library_integration_release_002\base'
$target = 'C:\Users\User\kicad_navswitch_library_integration_release_002\base'
foreach ($path in @('input\project\SparkFun_Qwiic_Navigation.kicad_pro', 'input\datasheets', 'software\OpenKiCad.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
$cli = 'C:\Users\User\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe'
if (-not (Test-Path -LiteralPath $cli)) { throw 'Missing v1.1 KiCad 10 installation' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
