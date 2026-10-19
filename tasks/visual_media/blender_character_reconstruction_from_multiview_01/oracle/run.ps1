$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\blender_character_reconstruction_from_multiview_01\base\output\submission'
New-Item -ItemType Directory -Path $output -Force | Out-Null
$sevenZip = 'C:\Program Files\7-Zip\7z.exe'
if (-not (Test-Path -LiteralPath $sevenZip)) { throw '7-Zip is unavailable' }
& $sevenZip x '.\assets\reference.7z' ('-o' + $output) -y | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not extract oracle reference' }
