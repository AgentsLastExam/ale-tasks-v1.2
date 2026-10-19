$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\saas_onepager_brand_refresh_instance_1\base\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -LiteralPath '.\assets\edited_onepager.png', '.\assets\edited_onepager.pptx' -Destination $output -Force
