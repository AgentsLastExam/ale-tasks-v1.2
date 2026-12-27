Goal: Isolate the foreground subject from the source composite clip and produce a video of that subject on a flat green-screen background, matching the look of the green target plate preview.

Workspace:
- Task folder: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky

Software:
- Use any available workflow. DaVinci Resolve is optional; its shortcut is E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\software\DaVinci Resolve.lnk
- No starter project is provided. You can import the inputs into a new Resolve project, but no project file is required for delivery.

Inputs:
- Input assets live under: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\input
- Source composite clip — the foreground subject already merged with its scene background: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\input\input.mp4
- Green target plate preview — a frame showing the expected look of the isolated subject on a flat green background: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\input\input.png

What to do:
- Isolate the actual foreground from each source frame, not a replacement subject or a repeated preview. Preserve its appearance, fine details, position and motion; keep its edges clean.
- Replace every non-subject pixel with a flat green (#00FF00) background so the result matches the green target plate preview.
- Do NOT keep any of the original scene background pixels in the final render — the only non-subject region of any output frame must be solid green.
- The green must be uniform throughout the picture and steady throughout the shot. Normal changes in decoded color from encoding are acceptable; visible background texture, flicker and non-green bars are not.

Output:
- Export/render to: E:\agenthle\visual_media\chroma_key_from_reference\crane_flyingsky\output\output.mp4
- Deliver 1280 × 544 at a constant 24 fps, exactly 241 decodable frames. Each output frame must match the corresponding source frame, from the opening pose through the last frame. Preserve the source raster without cropping, stretching or padding. The source has slightly non-square pixels (119:120); square-pixel exports at the same raster are acceptable.
- Make the keyed plate the default picture. For an MP4 with multiple video tracks, the first enabled video track is scored (the first video track if none is marked enabled). Audio and timecode are not scored.
- Wrong dimensions, cadence or frame count invalidate the delivery. Ordinary timestamp rounding and small differences in the last frame's display duration are acceptable. Only the MP4 is scored. Missing subject area reduces frame credit proportionally, in addition to losses for inaccurate shape and outline. Substantial background residue or changes to the visible subject's source colors can cost all credit for that frame.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started. This is workspace housekeeping, not a separate scoring criterion.
The user will evaluate your performance based on your delivered artifacts.
