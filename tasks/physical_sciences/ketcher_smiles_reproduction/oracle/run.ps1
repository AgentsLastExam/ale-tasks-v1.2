$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\ketcher_smiles_reproduction\7yy\output\submission.smi'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\submission.smi' -Destination $output -Force
