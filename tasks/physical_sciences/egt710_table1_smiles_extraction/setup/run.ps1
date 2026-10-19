$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\physical_sciences\egt710_table1_smiles_extraction\table1'
$target = 'C:\Users\User\egt710_table1_smiles_extraction\table1'
if (-not (Test-Path -LiteralPath "$source\input\source_paper.pdf")) { throw 'The original paper is missing.' }
if (-not (Test-Path -LiteralPath "$source\software\ChemInfo.url")) { throw 'The original shortcut is missing.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
