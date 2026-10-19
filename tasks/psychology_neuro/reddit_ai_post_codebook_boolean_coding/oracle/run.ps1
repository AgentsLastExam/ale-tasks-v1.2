$ErrorActionPreference = 'Stop'
$output = 'C:\Users\User\reddit_ai_post_codebook_boolean_coding\base\output\ai_addiction_annotations_output.xlsx'
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null
Copy-Item -LiteralPath '.\assets\ai_addiction_human_annotations_n95.xlsx' -Destination $output -Force
