The machine has 8 CPUs, 32 GB of memory and 20 GB of disk, no GPU and no network. `OMP_NUM_THREADS` is 8; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 8.

Create a butterfly wing-flap animation. You may use any software. Installed: Python 3.12 (`python`) with NumPy, SciPy, Pillow, OpenCV (headless), imageio, imageio-ffmpeg, PyAV, pandas and Matplotlib; `ffmpeg` and `ffprobe` with libx264; Blender 5.0 (`blender`).

Workspace:
- Task folder: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base

Visible inputs:
- Source butterfly artwork: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/input/butterfly.jpeg
- Detailed task spec: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/input/task_spec.md

What to do:
1. Use the provided butterfly image as the source artwork.
2. Keep the central body distinct from the left and right wings. Keep enough detail visible through each fold to see the wings move relative to the body and to follow the body's flight. A fold or flight path that cannot be distinguished from changes in the silhouette alone earns no credit for that motion.
3. Both wings should stay attached and appear to pivot near the wing-body joints, without squeezing the body along with them.
4. Show repeated wing rotation about the body axis or equivalent perspective deformation. Only the visible result is required; separate layers, masks and a particular rig are optional.
5. Produce exactly 4 complete wing flap cycles: open -> closed -> open. Start and finish open. Closed means a deep, near edge-on fold of the wings relative to the body, not a shallow flutter; the tips need not touch. Turning the whole butterfly is not a flap.
6. Move the butterfly along a smooth curved 2.5D-style path without abrupt jumps in position or velocity. Measure flight at the body, not the moving wings: at least 2 Y-direction turning points, each reversing by at least 4% of the frame height, a vertical swing of at least 12% of the frame height, and horizontal travel spanning at least a quarter of the frame width.
7. Keep the whole butterfly inside the frame for the whole clip.
8. Keep the source's internal pattern recognizable at each opening throughout the clip.
9. Use a uniform dark background with clear contrast, such as black or RGB (64, 64, 64). Target luma (0.299 R + 0.587 G + 0.114 B on a 0–255 scale) at most 80. The scorer allows four luma levels for encoding drift. Excess brightness above 84 or an uneven background reduces earned credit gradually by up to 10%. The butterfly must remain identifiable and trackable.

Export requirements:
- Export one H.264 MP4.
- Frame rate: 30 fps.
- Duration: 4.0 to 5.5 seconds.
- Save the final render exactly here: /media/user/data/agenthle/visual_media/butterfly_flap_animation/base/output/output.mp4

Do not modify files under input/. Write only the final MP4 under output/.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
