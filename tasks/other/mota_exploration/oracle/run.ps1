$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\mota_exploration\mota_24_ez\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -Path '.\assets\reference\*.png' -Destination $output -Force
