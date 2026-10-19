$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\engineering\robotics_blender_tabletop_reconstruction\base'
$target = 'C:\Users\User\robotics_blender_tabletop_reconstruction\base'
foreach ($path in @('input\export_spec.json', 'input\floor_plan.png', 'input\reference_render.png', 'input\meshes', 'software\run_blender_portable.ps1', 'software\download_blender_portable.ps1')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
$installed = 'C:\Program Files\Blender Foundation\Blender 5.0'
$portable = "$target\software\blender-5.0.1-windows-x64"
if ((Test-Path -LiteralPath "$installed\blender.exe") -and -not (Test-Path -LiteralPath $portable)) {
    $version = (& "$installed\blender.exe" --version | Select-Object -First 1)
    if ($version -match '^Blender 5\.0\.1') {
        New-Item -ItemType Junction -Path $portable -Target $installed | Out-Null
    }
}
