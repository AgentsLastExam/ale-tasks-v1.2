$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\physical_sciences\ketcher_smiles_reproduction\7yy'
$target = 'C:\Users\User\ketcher_smiles_reproduction\7yy'
if (-not (Test-Path -LiteralPath "$source\input\structure.svg")) { throw 'The original structure is missing.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input" -Destination $target -Recurse -Force
Copy-Item -LiteralPath "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
