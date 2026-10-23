$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'assets'
$sourceInput = Join-Path $source 'original_input'
$sourceSoftware = Join-Path $source 'original_software'
$target = 'C:\Users\User\taxform_4_1\variant_1'
foreach ($path in @("$sourceInput\instruction.txt", "$sourceInput\formw2_input.json", "$sourceInput\forms\formw2.html", "$sourceInput\forms\form1040.html", "$sourceInput\forms\form-handler.js", "$sourceSoftware\start_http_server.bat")) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing tax-form input: $path" }
}
New-Item -ItemType Directory -Path $target, "$target\input", "$target\software" -Force | Out-Null
Get-ChildItem -LiteralPath $sourceInput -Force | Copy-Item -Destination "$target\input" -Recurse -Force
Get-ChildItem -LiteralPath $sourceSoftware -Force | Copy-Item -Destination "$target\software" -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
