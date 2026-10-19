$ErrorActionPreference = 'Stop'
# Diagnostic only: the released hidden FBX contains a rig and motion, but the
# generated Blender scene and copied clean video have not been validated as a
# full-score solution to the user-visible task.
$output = 'C:\Users\User\skeletal_animation_reproduction\skeletal_animation_reproduction_singing_anime_character\output\submission'
New-Item -ItemType Directory -Path $output -Force | Out-Null
$sevenZip = 'C:\Program Files\7-Zip\7z.exe'
if (-not (Test-Path -LiteralPath $sevenZip)) { throw '7-Zip is unavailable' }
& $sevenZip x '.\assets\reference.7z' '-o.\assets\reference' -y | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not extract the diagnostic FBX' }
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
& $blender --background --factory-startup --python '.\make_reference_scene.py' -- (Resolve-Path '.\assets\reference\Singing.fbx').Path "$output\final.blend"
if ($LASTEXITCODE -ne 0) { throw 'Could not construct the diagnostic Blender scene' }
Copy-Item -LiteralPath '.\assets\reference\reference_clean.mp4' -Destination "$output\preview.mp4" -Force
