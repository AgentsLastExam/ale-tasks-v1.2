$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\human_mesh_animation_reproduction\base'
$target = 'C:\Users\User\human_mesh_animation_reproduction\base'
foreach ($path in @('input\character.obj', 'input\character.mtl', 'input\reference.mp4', 'software\launch_blender.bat', 'software\README.txt')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
if (-not (Test-Path -LiteralPath 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe')) { throw 'Missing approved Blender 5.0 runtime' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
