$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\odoo\odoo_compact'
$target = 'C:\Users\User\odoo\odoo_compact'
foreach ($path in @('input\prompt.txt', 'software\launch_odoo.cmd')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
& C:\Python312\python.exe .\setup.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
