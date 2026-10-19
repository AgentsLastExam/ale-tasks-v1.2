$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\taxform_4_1\variant_1'
$target = 'C:\Users\User\taxform_4_1\variant_1'
foreach ($path in @('input\instruction.txt', 'input\formw2_input.json', 'input\forms\formw2.html', 'input\forms\form1040.html', 'input\forms\form-handler.js', 'software\start_http_server.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing tax-form input: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
