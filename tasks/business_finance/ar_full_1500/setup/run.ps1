$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$sourceInput = Join-Path $source 'original_input'
$sourceSoftware = Join-Path $source 'original_software'
$target = 'C:\Users\User\ar_full_1500\base'
if (-not (Test-Path -LiteralPath "$sourceInput\file_list.txt")) { throw 'Missing report list' }
New-Item -ItemType Directory -Path $target, "$target\input" -Force | Out-Null
Get-ChildItem -LiteralPath $sourceInput -Force | Copy-Item -Destination "$target\input" -Recurse -Force
if (Test-Path -LiteralPath $sourceSoftware) {
    New-Item -ItemType Directory -Path "$target\software" -Force | Out-Null
    Get-ChildItem -LiteralPath $sourceSoftware -Force | Copy-Item -Destination "$target\software" -Recurse -Force
}
New-Item -ItemType Directory -Path "$target\output\downloads" -Force | Out-Null
