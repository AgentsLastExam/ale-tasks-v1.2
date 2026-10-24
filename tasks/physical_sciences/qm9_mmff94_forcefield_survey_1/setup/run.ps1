$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$target = 'C:\Users\User\qm9_mmff94_forcefield_survey_1\base'
$archive = Join-Path $source 'original_input\dsgdb9nsd.xyz.tar.bz2'
if (-not (Test-Path -LiteralPath $archive -PathType Leaf)) { throw 'Missing QM9 archive' }
New-Item -ItemType Directory -Path "$target\input", "$target\output" -Force | Out-Null
Copy-Item -LiteralPath $archive -Destination "$target\input" -Force
foreach ($name in @('uncharacterized_ids.json', 'survey_protocol.json')) {
    Copy-Item -LiteralPath (Join-Path $source $name) -Destination "$target\input" -Force
}
