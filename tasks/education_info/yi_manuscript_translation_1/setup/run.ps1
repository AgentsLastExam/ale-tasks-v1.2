$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$sourceInput = Join-Path $source 'original_input'
$sourceSoftware = Join-Path $source 'original_software'
$target = 'C:\Users\User\yi_manuscript_translation_1\base'
foreach ($path in @("$sourceInput\question.txt", "$sourceInput\inscription.png", "$sourceInput\reference_materials", "$sourceSoftware\launch_viewer.cmd")) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing task input: $path" }
}
New-Item -ItemType Directory -Path $target, "$target\input", "$target\software", "$target\output" -Force | Out-Null
Get-ChildItem -LiteralPath $sourceInput -Force | Copy-Item -Destination "$target\input" -Recurse -Force
Get-ChildItem -LiteralPath $sourceSoftware -Force | Copy-Item -Destination "$target\software" -Recurse -Force
