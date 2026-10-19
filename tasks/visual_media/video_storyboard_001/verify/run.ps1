$ErrorActionPreference = 'Stop'
& C:\Python312\python.exe .\verify.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
