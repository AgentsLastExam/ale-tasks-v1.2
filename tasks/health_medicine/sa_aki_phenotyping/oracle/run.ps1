$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\sa_aki_phenotyping\base\output\sa_aki_patients.csv'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\sa_aki_patients.csv' -Destination $output -Force
