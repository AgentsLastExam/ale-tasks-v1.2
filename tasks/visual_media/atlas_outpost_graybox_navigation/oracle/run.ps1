$ErrorActionPreference = 'Stop'
$base = 'C:\Users\User\atlas_outpost_graybox_navigation\base'
New-Item -ItemType Directory -Path "$base\output" -Force | Out-Null
Copy-Item -Path "$base\input\*" -Destination "$base\output" -Recurse -Force
& C:\Python312\python.exe .\scoring_probe.py "$base\output"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
