The machine has 8 CPUs, 32 GB of memory and 20 GB of disk, no GPU and no network. `OMP_NUM_THREADS` is 8; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 8.

Create a butterfly wing-flap animation. You may use any software. Installed: Python 3.12 (`python`) with NumPy, SciPy, Pillow, OpenCV (headless), imageio, imageio-ffmpeg, PyAV, pandas and Matplotlib; `ffmpeg` and `ffprobe` with libx264; Blender 5.0 (`blender`).

Workspace:
- Task folder: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base

Visible inputs:
- Source butterfly artwork: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/input/butterfly.jpeg
- Detailed task spec: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/input/task_spec.md

What to do:
1. Use the provided butterfly image as the source artwork.
2. Split or mask the butterfly into a central body plus left and right wings.
3. Set wing anchor points near the wing-body joints.
4. Animate the wings with repeated Y-rotation or equivalent perspective deformation.
5. Produce exactly 4 complete wing flap cycles: open -> closed -> open.
6. Move the butterfly along a smooth curved 2.5D-style path through the frame with at least 2 Y-direction turning points; each turn reverses by at least 4% of the frame height, the vertical swing spans at least 12% of the frame height, and the horizontal travel spans at least a quarter of the frame width.
7. Keep the whole butterfly inside the frame for the whole clip.
8. Keep the butterfly texture recognizably tied to the source image at fully open moments.
9. Use a plain dark or black background so the butterfly motion remains clear.

Export requirements:
- Export one H.264 MP4.
- Frame rate: 30 fps.
- Duration: 4.0 to 5.5 seconds.
- Save the final render exactly here: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/output/output.mp4

Do not modify files under input/. Write only the final MP4 under output/.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
