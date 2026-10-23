$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets\public'
$target = 'C:\Users\User\ketcher_smiles_reproduction\7yy'
if (-not (Test-Path -LiteralPath "$source\input\structure.svg")) { throw 'The original structure is missing.' }
New-Item -ItemType Directory -Path $target, "$target\input", "$target\software" -Force | Out-Null
Get-ChildItem -LiteralPath "$source\input" -Force | Copy-Item -Destination "$target\input" -Recurse -Force
Get-ChildItem -LiteralPath "$source\software" -Force | Copy-Item -Destination "$target\software" -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
