$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\butterfly_flap_animation\base'
$target = 'C:\Users\User\butterfly_flap_animation\base'
if (-not (Test-Path -LiteralPath "$source\input\butterfly.jpeg")) { throw 'Missing source artwork.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
Copy-Item -LiteralPath '.\assets\task_spec.md' -Destination "$target\input\task_spec.md" -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
