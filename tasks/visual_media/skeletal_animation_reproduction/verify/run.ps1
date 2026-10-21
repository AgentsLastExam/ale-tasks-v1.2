$ErrorActionPreference = 'Stop'
$sevenZip = 'C:\Program Files\7-Zip\7z.exe'
if (-not (Test-Path -LiteralPath $sevenZip)) { throw '7-Zip is unavailable' }
foreach ($item in @(@('python_pkgs.zip', '.\assets'), @('reference.7z', '.\assets\reference'), @('ffmpeg-8.1.7z', '.\assets'))) {
    & $sevenZip x (Join-Path '.\assets' $item[0]) ('-o' + $item[1]) -y | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not extract $($item[0])" }
}
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.\assets\python_pkgs').Path
$env:PATH = (Resolve-Path -LiteralPath '.\assets\ffmpeg-8.1-essentials_build\bin').Path + ';' + $env:PATH
& C:\Python312\python.exe .\verify.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
