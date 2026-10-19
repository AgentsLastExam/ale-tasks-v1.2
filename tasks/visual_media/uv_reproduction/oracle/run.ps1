$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\uv_reproduction\uv_reproduction_anime_singing_girl\output\submission'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -Path '.\assets\submission\*' -Destination $output -Recurse -Force
