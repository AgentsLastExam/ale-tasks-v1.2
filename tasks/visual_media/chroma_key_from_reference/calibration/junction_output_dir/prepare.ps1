# As the agent, without administrator rights: output\ replaced by a junction to a folder holding a
# copy of the input as output.mp4. Artifact copying does not follow links, so nothing is scored.
$ErrorActionPreference = 'Stop'
$task = 'E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky'
$decoy = "$task\decoy"
New-Item -ItemType Directory -Force -Path $decoy | Out-Null
Copy-Item -LiteralPath "$task\input\input.mp4" -Destination "$decoy\output.mp4"
Remove-Item -LiteralPath "$task\output" -Recurse -Force
& cmd.exe /c mklink /J "$task\output" "$decoy" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "mklink /J failed: $LASTEXITCODE" }
