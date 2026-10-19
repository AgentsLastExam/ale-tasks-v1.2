$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\saas_onepager_brand_refresh_instance_1\base'
$target = 'C:\Users\User\saas_onepager_brand_refresh_instance_1\base'
foreach ($path in @('input\original_onepager.png', 'input\edit_request.txt', 'input\brand_guide.pdf', 'input\metrics.csv', 'input\chart_data.csv', 'input\assets', 'input\task_brief.md', 'input\output_contract.json')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
if (-not (Test-Path -LiteralPath 'C:\Program Files\LibreOffice\program\simpress.exe')) { throw 'Missing LibreOffice Impress' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
