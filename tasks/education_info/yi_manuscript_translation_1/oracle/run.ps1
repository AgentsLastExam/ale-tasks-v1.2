$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\yi_manuscript_translation_1\base\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -LiteralPath '.\assets\bounding_box.json', '.\assets\report.txt' -Destination $output -Force
