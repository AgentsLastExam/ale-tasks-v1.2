$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\uv_reproduction\uv_reproduction_anime_singing_girl\input'
$verified = Join-Path $PSScriptRoot 'assets\public\input'
$target = 'C:\Users\User\uv_reproduction\uv_reproduction_anime_singing_girl'
foreach ($path in @('manifest.json', 'reference_images\target_uv_layout.png')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
foreach ($path in @('singing_raw.obj', 'reference_images\target_material_preview.png', 'reference_images\target_checker_preview.png')) {
    if (-not (Test-Path -LiteralPath "$verified\$path" -PathType Leaf)) { throw "Missing staged task dependency: $path" }
}
if (-not (Get-ChildItem -LiteralPath 'C:\Program Files\Blender Foundation' -Filter 'Blender *' -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'blender.exe') })) {
    throw 'Missing Blender installation'
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
Copy-Item -LiteralPath "$verified\singing_raw.obj" -Destination "$target\input\singing_raw.obj" -Force
foreach ($name in @('target_material_preview.png', 'target_checker_preview.png')) {
    Copy-Item -LiteralPath "$verified\reference_images\$name" -Destination "$target\input\reference_images\$name" -Force
}
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
