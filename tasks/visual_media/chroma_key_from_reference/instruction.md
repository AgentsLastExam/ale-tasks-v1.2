Goal: Isolate the foreground subject from the source composite clip and produce a video of that subject on a flat green-screen background, matching the look of the green target plate preview.

Workspace:
- Task folder: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky

Software:
- Launch DaVinci Resolve using: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\software\DaVinci Resolve.lnk
- No starter `.drp` project is packaged with this task. Create a new Resolve project yourself for the task run.

Inputs:
- Input assets live under: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\input
- Source composite clip — the foreground subject already merged with its scene background: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\input\input.mp4
- Green target plate preview — a frame showing the expected look of the isolated subject on a flat green background: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\input\input.png

What to do:
- Create a new Resolve project and import the task assets from the task folder.
- Matte/roto the foreground subject out of the source composite clip — separate the subject from its merged scene background.
- Replace every non-subject pixel with a flat green (#00FF00) background so the result matches the green target plate preview.
- Do NOT keep any of the original scene background pixels in the final render — the only non-subject region of any output frame must be solid green.
- The final video must show only the isolated foreground subject on a solid green background, for every frame.

Output:
- Export/render to: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\output\output.mp4

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
