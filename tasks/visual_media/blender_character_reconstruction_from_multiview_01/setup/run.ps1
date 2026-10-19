$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\blender_character_reconstruction_from_multiview_01\base'
$target = 'C:\Users\User\blender_character_reconstruction_from_multiview_01\base'
foreach ($path in @('input\modeling_brief.md', 'input\scale_orientation_guide.json', 'input\validation_views.json', 'input\view_front.png', 'input\view_side.png', 'input\view_back.png', 'input\view_front_three_quarter.png', 'input\view_back_three_quarter.png', 'software\open_blender.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
if (-not ((Test-Path -LiteralPath 'C:\Softwares\Blender-5.0.1\blender.exe') -or (Test-Path -LiteralPath 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'))) { throw 'Missing approved Blender 5.0 runtime' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
