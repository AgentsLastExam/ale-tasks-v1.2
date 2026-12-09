"""Build-time smoke test, run as the agent with a scratch HOME (cwd).

python smoke_test.py            the Python packages, ffmpeg/ffprobe, imageio-ffmpeg and PyAV
blender -b --python smoke_test.py -- --blender
                                Blender renders 30 frames with Cycles on the CPU into an H.264 MP4
"""

import glob
import os
import subprocess
import sys

BASE = "/media/user/data/agenthle/visual_media/butterfly_flap_animation/base"


def python_side():
    import av
    import cv2
    import imageio
    import imageio_ffmpeg
    import matplotlib
    import numpy as np
    import pandas
    import PIL
    import scipy

    for mod in (np, scipy, pandas, matplotlib, cv2, PIL, imageio, av):
        print(mod.__name__, mod.__version__)
    print("imageio_ffmpeg", imageio_ffmpeg.__version__, imageio_ffmpeg.get_ffmpeg_exe())
    assert cv2.getNumThreads() == 8, cv2.getNumThreads()
    img = cv2.imread(f"{BASE}/input/butterfly.jpeg")
    assert img is not None and img.shape == (755, 1000, 3), None if img is None else img.shape

    frames = [np.full((72, 128, 3), (i * 8) % 255, np.uint8) for i in range(30)]
    # ffmpeg on PATH, libx264
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "128x72",
                          "-r", "30", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "ffmpeg.mp4"],
                         stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.tobytes())
    p.stdin.close()
    assert p.wait() == 0
    # imageio with imageio-ffmpeg's bundled binary
    with imageio.get_writer("imageio.mp4", fps=30, codec="libx264") as w:
        for f in frames:
            w.append_data(f)
    # PyAV
    with av.open("pyav.mp4", "w") as c:
        s = c.add_stream("libx264", rate=30)
        s.width, s.height, s.pix_fmt = 128, 72, "yuv420p"
        for f in frames:
            for pk in s.encode(av.VideoFrame.from_ndarray(f, format="bgr24")):
                c.mux(pk)
        for pk in s.encode():
            c.mux(pk)
    for name in ("ffmpeg.mp4", "imageio.mp4", "pyav.mp4"):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                              "-show_entries", "stream=codec_name,nb_read_frames", "-of", "csv=p=0", name],
                             capture_output=True, text=True, check=True).stdout.strip()
        assert out.startswith("h264,") and int(out.split(",")[1]) >= 28, (name, out)
        cap = cv2.VideoCapture(name)
        ok, _ = cap.read()
        assert ok, name
        print(name, out)


def blender_side():
    import bpy

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 128, 72, 100
    scene.render.fps = 30
    scene.frame_start, scene.frame_end = 1, 30
    scene.render.image_settings.media_type = "VIDEO" if hasattr(scene.render.image_settings, "media_type") else scene.render.image_settings.file_format
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = os.path.join(os.getcwd(), "blender_")
    bpy.ops.render.render(animation=True)
    made = glob.glob(os.path.join(os.getcwd(), "blender_*.mp4"))
    assert len(made) == 1, made
    os.replace(made[0], os.path.join(os.getcwd(), "blender.mp4"))
    print("blender", bpy.app.version_string, "rendered", made[0])


if __name__ == "__main__":
    if "--blender" in sys.argv:
        blender_side()
    else:
        python_side()
