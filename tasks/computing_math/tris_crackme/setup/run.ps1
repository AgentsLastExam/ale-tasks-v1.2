$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\computing_math\tris_crackme\base'
$target = 'C:\Users\User\tris_crackme\base'
if (-not (Test-Path -LiteralPath "$source\input\tris.exe")) { throw 'The original crackme is missing.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input" -Destination $target -Recurse -Force
if (Test-Path -LiteralPath "$source\software") {
    Copy-Item -LiteralPath "$source\software" -Destination $target -Recurse -Force
}
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
