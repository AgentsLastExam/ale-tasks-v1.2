"""Encode a PNG sequence into an H.264 MP4 at 30 fps with Blender's video sequencer.

usage: blender -b --python encode_blender.py -- <frames dir> <out.mp4>
"""
import glob
import os
import sys

import bpy

frames_dir, out = sys.argv[sys.argv.index("--") + 1:][:2]
files = sorted(glob.glob(os.path.join(frames_dir, "*.png")))
scene = bpy.context.scene
scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 1920, 1080, 100
scene.render.fps, scene.render.fps_base = 30, 1.0
scene.frame_start, scene.frame_end = 1, len(files)
seq = scene.sequence_editor_create()
strips = seq.strips if hasattr(seq, "strips") else seq.sequences
strip = strips.new_image("frames", files[0], channel=1, frame_start=1)
for f in files[1:]:
    strip.elements.append(os.path.basename(f))
if hasattr(scene.render.image_settings, "media_type"):
    scene.render.image_settings.media_type = "VIDEO"
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "HIGH"
stem = os.path.join(os.path.dirname(out), "blender_render_")
scene.render.filepath = stem
bpy.ops.render.render(animation=True)
made = glob.glob(stem + "*.mp4")
assert len(made) == 1, made
os.replace(made[0], out)
