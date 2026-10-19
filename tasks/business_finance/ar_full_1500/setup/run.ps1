$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\ar_full_1500\base'
$target = 'C:\Users\User\ar_full_1500\base'
if (-not (Test-Path -LiteralPath "$source\input\file_list.txt")) { throw 'Missing report list' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input" -Destination $target -Recurse -Force
if (Test-Path -LiteralPath "$source\software") { Copy-Item -LiteralPath "$source\software" -Destination $target -Recurse -Force }
New-Item -ItemType Directory -Path "$target\output\downloads" -Force | Out-Null
