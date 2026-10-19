$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\lenacapavir_sar_table2_extraction\table2\output\submission.csv'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\submission.csv' -Destination $output -Force
