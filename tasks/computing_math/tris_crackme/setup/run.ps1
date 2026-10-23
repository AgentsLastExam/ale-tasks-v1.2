$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$target = 'C:\Users\User\tris_crackme\base'
if (-not (Test-Path -LiteralPath "$source\original_input\tris.exe")) { throw 'The original crackme is missing.' }
New-Item -ItemType Directory -Path $target, "$target\input" -Force | Out-Null
Get-ChildItem -LiteralPath "$source\original_input" -Force | Copy-Item -Destination "$target\input" -Recurse -Force
if (Test-Path -LiteralPath "$source\original_software") {
    New-Item -ItemType Directory -Path "$target\software" -Force | Out-Null
    Get-ChildItem -LiteralPath "$source\original_software" -Force | Copy-Item -Destination "$target\software" -Recurse -Force
}
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
