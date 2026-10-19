$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\atlas_outpost_graybox_navigation\base'
$target = 'C:\Users\User\atlas_outpost_graybox_navigation\base'
foreach ($path in @('input\TASK_PROMPT.md', 'input\blender\atlas_outpost_blockout.blend', 'input\exports\atlas_outpost_blockout.gltf', 'input\godot\scenes\atlas_outpost_validation.tscn', 'software\open_blender.bat', 'software\open_godot.bat')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
