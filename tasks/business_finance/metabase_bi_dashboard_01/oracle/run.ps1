$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\metabase_bi_dashboard_01\base\output\dashboard_metrics.json'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\dashboard_metrics.json' -Destination $output -Force
