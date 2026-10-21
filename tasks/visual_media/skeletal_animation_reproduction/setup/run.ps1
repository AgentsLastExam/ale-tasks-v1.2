$ErrorActionPreference = 'Stop'
$variant = 'skeletal_animation_reproduction_singing_anime_character'
$source = "E:\agenthle\visual_media\skeletal_animation_reproduction\$variant"
$target = "C:\Users\User\skeletal_animation_reproduction\$variant"
foreach ($path in @('input\Singing.obj', 'input\Singing.mtl', 'input\Singing.fbm\s.png', 'input\Singing.fbm\s-n.png', 'input\reference.mp4', 'input\task_brief.md', 'software\launch_blender.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path" -PathType Leaf)) { throw "Missing task dependency file: $path" }
}
if (-not (Test-Path -LiteralPath 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' -PathType Leaf)) { throw 'Missing Blender runtime' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
