$ErrorActionPreference = 'Stop'
$source = 'E:\agenthle\psychology_neuro\reddit_ai_post_codebook_boolean_coding\base'
$target = 'C:\Users\User\reddit_ai_post_codebook_boolean_coding\base'
if (-not (Test-Path -LiteralPath "$source\input\ai_addiction_dataset_n95.xlsx")) { throw 'The original dataset is missing.' }
New-Item -ItemType Directory -Path $target -Force | Out-Null
Copy-Item -LiteralPath "$source\input" -Destination $target -Recurse -Force
Copy-Item -LiteralPath "$source\software" -Destination $target -Recurse -Force
New-Item -ItemType Directory -Path "$target\output" -Force | Out-Null
