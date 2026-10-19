$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\visual_media\video_storyboard_001\base'
$target = 'C:\Users\User\video_storyboard_001\base'
foreach ($path in @('input\Yasuji_Murata-_A_Wolf_is_a_Wolf_(1931).ogv', 'input\video_storyboard_qa_set.docx', 'software\launch_word_processor.cmd')) {
    if (-not (Test-Path -LiteralPath "$source\$path")) { throw "Missing task dependency: $path" }
}
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input", "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
