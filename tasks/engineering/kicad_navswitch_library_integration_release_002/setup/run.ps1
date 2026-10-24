$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\engineering\kicad_navswitch_library_integration_release_002\base'
$staged = Join-Path $PSScriptRoot 'assets'
$target = 'C:\Users\User\kicad_navswitch_library_integration_release_002\base'
foreach ($path in @('input\project\SparkFun_Qwiic_Navigation.kicad_pro', 'input\datasheets')) {
    if (-not (Test-Path -LiteralPath "$staged\$path")) { throw "Missing staged task dependency: $path" }
}
if (-not (Test-Path -LiteralPath "$source\software\OpenKiCad.bat")) { throw 'Missing task dependency: software\OpenKiCad.bat' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$staged\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
