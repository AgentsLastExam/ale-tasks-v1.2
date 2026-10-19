$ErrorActionPreference = 'Stop'
$archive = Resolve-Path -LiteralPath '.\assets\python_pkgs.zip'
Expand-Archive -LiteralPath $archive -DestinationPath '.\assets' -Force
Expand-Archive -LiteralPath '.\assets\ffprobe.zip' -DestinationPath '.\assets' -Force
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.\assets\python_pkgs').Path
$env:PATH = "$(Resolve-Path -LiteralPath '.\assets\bin');$env:PATH"
& C:\Python312\python.exe .\verify.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
