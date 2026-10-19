$ErrorActionPreference = 'Stop'
$archive = Resolve-Path -LiteralPath '.\assets\python_pkgs.zip'
Expand-Archive -LiteralPath $archive -DestinationPath '.\assets' -Force
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.\assets\python_pkgs').Path
& C:\Python312\python.exe .\verify.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
