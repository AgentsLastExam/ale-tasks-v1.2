$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\other\mota_exploration\mota_24_ez'
$target = 'C:\Users\User\mota_exploration\mota_24_ez'
foreach ($path in @('input\mota-24.swf', 'input\mota_template', 'software\Ruffle.lnk')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
