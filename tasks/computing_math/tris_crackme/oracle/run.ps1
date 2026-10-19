$ErrorActionPreference = 'Stop'
& C:\Python312\python.exe .\assets\solve.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
