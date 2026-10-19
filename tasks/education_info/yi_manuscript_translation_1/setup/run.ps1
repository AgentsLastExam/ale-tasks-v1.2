$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\education_info\yi_manuscript_translation_1\base'
$target = 'C:\Users\User\yi_manuscript_translation_1\base'
foreach ($path in @('input\question.txt', 'input\inscription.png', 'input\reference_materials', 'software\launch_viewer.cmd')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task input: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
