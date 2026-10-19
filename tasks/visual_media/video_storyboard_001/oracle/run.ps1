$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\video_storyboard_001\base\output'
New-Item -ItemType Directory -Path $output -Force | Out-Null
Copy-Item -LiteralPath '.\assets\reference_storyboard.docx' -Destination "$output\storyboard.docx" -Force
