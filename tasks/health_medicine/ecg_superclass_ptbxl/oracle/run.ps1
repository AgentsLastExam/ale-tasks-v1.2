$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\output\predictions.csv'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\predictions.csv' -Destination $output -Force
