$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\blender_character_reconstruction_from_multiview_01\base'
$staged = Join-Path $PSScriptRoot 'assets\original_input'
$target = 'C:\Users\User\blender_character_reconstruction_from_multiview_01\base'
foreach ($path in @('modeling_brief.md', 'scale_orientation_guide.json', 'validation_views.json', 'view_front.png', 'view_side.png', 'view_back.png', 'view_front_three_quarter.png', 'view_back_three_quarter.png')) {
    if (-not (Test-Path -LiteralPath "$staged\$path")) { throw "Missing staged task dependency: $path" }
}
if (-not (Test-Path -LiteralPath "$source\software\open_blender.bat")) { throw 'Missing task dependency: software\open_blender.bat' }
if (-not ((Test-Path -LiteralPath 'C:\Softwares\Blender-5.0.1\blender.exe') -or (Test-Path -LiteralPath 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'))) { throw 'Missing approved Blender 5.0 runtime' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath $staged -Destination "$target\input" -Recurse -Force
Copy-Item -LiteralPath "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
