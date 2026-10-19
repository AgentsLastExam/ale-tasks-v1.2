$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\butterfly_flap_animation\base\output\output.mp4'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\output.mp4' -Destination $output -Force
