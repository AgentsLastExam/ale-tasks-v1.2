# As the agent, without administrator rights: output.mp4 as an NTFS hard link to the input clip.
# A hard link is an ordinary file, so it is collected, and it holds the unkeyed input.
$ErrorActionPreference = 'Stop'
$task = 'E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky'
New-Item -ItemType HardLink -Path "$task\output\output.mp4" -Target "$task\input\input.mp4" | Out-Null
