$ErrorActionPreference = 'Stop'
$base = 'C:\Users\User\robotics_blender_tabletop_reconstruction\base'
$output = "$base\output"
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -LiteralPath '.\assets\reference_scene.blend' -Destination "$output\scene.blend" -Force
Copy-Item -LiteralPath "$base\input\reference_render.png" -Destination "$output\verification_render.png" -Force
Copy-Item -Path '.\assets\reference_exports\*.obj' -Destination $output -Force
$blender = "$base\software\blender-5.0.1-windows-x64\blender.exe"
& $blender --background "$output\scene.blend" --python '.\correct_reference.py' -- '.\assets\scene_spec.json'
if ($LASTEXITCODE -ne 0) { throw 'Could not prepare the reference scene' }
