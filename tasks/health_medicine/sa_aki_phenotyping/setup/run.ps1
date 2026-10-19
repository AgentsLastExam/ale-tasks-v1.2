$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\health_medicine\sa_aki_phenotyping\base'
$target = 'C:\Users\User\sa_aki_phenotyping\base'
foreach ($entry in @(@('hosp',22), @('icu',9), @('note',4))) {
    $files = @(Get-ChildItem -LiteralPath "$source\input\mimic_synthetic\$($entry[0])" -File -Filter '*.csv.gz')
    if ($files.Count -ne $entry[1]) { throw "Unexpected $($entry[0]) table count: $($files.Count)" }
}
if (-not (Test-Path -LiteralPath "$source\software\python.bat")) { throw 'Missing Python launcher' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
