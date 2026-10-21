$ErrorActionPreference = 'Stop'
$sevenZip = 'C:\Program Files\7-Zip\7z.exe'
if (-not (Test-Path -LiteralPath $sevenZip)) { throw '7-Zip is unavailable' }
& $sevenZip x '.\assets\reference.7z' '-o.\assets\reference' -y | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not extract reference.7z' }
Expand-Archive -LiteralPath '.\assets\python_pkgs.zip' -DestinationPath '.\assets' -Force
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.\assets\python_pkgs').Path
& C:\Python312\python.exe .\verify.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
