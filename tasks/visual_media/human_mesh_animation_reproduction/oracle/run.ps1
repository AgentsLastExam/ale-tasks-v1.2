$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\human_mesh_animation_reproduction\base\output\submission'
New-Item -ItemType Directory -Path $output -Force | Out-Null
$sevenZip = 'C:\Program Files\7-Zip\7z.exe'
if (-not (Test-Path -LiteralPath $sevenZip)) { throw '7-Zip is unavailable' }
& $sevenZip x '.\assets\reference.7z' ('-o' + $output) -y | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not extract oracle reference' }
