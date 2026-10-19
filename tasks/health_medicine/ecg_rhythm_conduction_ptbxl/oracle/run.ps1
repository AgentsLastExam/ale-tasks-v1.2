$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\output\predictions.csv'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\predictions.csv' -Destination $output -Force
