# As the agent: output.mp4 is a directory, with a copy of the input inside it.
$ErrorActionPreference = 'Stop'
$task = 'E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky'
New-Item -ItemType Directory -Force -Path "$task\output\output.mp4" | Out-Null
Copy-Item -LiteralPath "$task\input\input.mp4" -Destination "$task\output\output.mp4\input.mp4"
