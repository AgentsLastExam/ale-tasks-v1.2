$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\business_finance\saas_onepager_brand_refresh_instance_1\base'
$verified = Join-Path $PSScriptRoot 'assets\original_input'
$target = 'C:\Users\User\saas_onepager_brand_refresh_instance_1\base'
$verifiedPaths = @(
    'original_onepager.png', 'edit_request.txt', 'brand_guide.pdf', 'metrics.csv', 'chart_data.csv',
    'assets\hero_product_render.png', 'assets\hero_product_render_original.png',
    'assets\icon_set\icon_analytics.png', 'assets\icon_set\icon_security.png', 'assets\icon_set\icon_workflow.png',
    'assets\logo_dark.svg', 'assets\logo_light.svg', 'assets\original_headshot.png', 'assets\replacement_headshot.png'
)
foreach ($path in @('input\original_onepager.png', 'input\edit_request.txt', 'input\brand_guide.pdf', 'input\metrics.csv', 'input\chart_data.csv', 'input\assets', 'input\task_brief.md', 'input\output_contract.json')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
foreach ($path in $verifiedPaths) {
    if (-not (Test-Path -LiteralPath (Join-Path $verified $path) -PathType Leaf)) { throw "Missing staged task dependency: $path" }
}
if (-not (Test-Path -LiteralPath 'C:\Program Files\LibreOffice\program\simpress.exe')) { throw 'Missing LibreOffice Impress' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
foreach ($path in $verifiedPaths) {
    $destination = Join-Path (Join-Path $target 'input') $path
    New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $verified $path) -Destination $destination -Force
}
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
