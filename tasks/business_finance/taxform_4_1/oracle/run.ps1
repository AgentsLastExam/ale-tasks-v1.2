$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\taxform_4_1\variant_1\output\form1040_output.json'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\form1040_output.json' -Destination $output -Force
