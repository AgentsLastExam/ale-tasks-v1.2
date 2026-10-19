$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\equity_research_summary\tsla_fy2023\output\TSLA_Financial_Summary.xlsx'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\TSLA_Financial_Summary.xlsx' -Destination $output -Force
