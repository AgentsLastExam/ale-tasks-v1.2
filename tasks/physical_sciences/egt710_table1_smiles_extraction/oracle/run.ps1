$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\egt710_table1_smiles_extraction\table1\output\submission.csv'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\submission.csv' -Destination $output -Force
