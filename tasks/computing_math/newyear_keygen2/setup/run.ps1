$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\computing_math\newyear_keygen2\base'
$target = 'C:\Users\User\newyear_keygen2\base'
if (-not (Test-Path -LiteralPath "$source\input\crackme.exe")) { throw 'The original crackme is missing.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
