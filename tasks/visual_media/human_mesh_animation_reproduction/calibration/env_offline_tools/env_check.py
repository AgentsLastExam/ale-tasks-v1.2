"""Build-time smoke test, run as the agent: the software the instruction names works offline.

usage: python smoke_test.py <task input dir>
"""

import json
import subprocess
import sys

INPUT = sys.argv[1]
VIDEO = f"{INPUT}/reference.mp4"


def blender(code: str) -> str:
    out = subprocess.run(["blender", "--background", "--python-expr", code],
                         capture_output=True, text=True, timeout=900)
    text = out.stdout + out.stderr
    if out.returncode != 0 or "SMOKE_OK" not in out.stdout:
        raise SystemExit(f"Blender check failed:\n{text[-4000:]}")
    return next(line for line in out.stdout.splitlines() if line.startswith("SMOKE_OK"))


version = subprocess.run(["blender", "--version"], capture_output=True, text=True).stdout
assert version.startswith("Blender 5.0.1"), version

# MPFB is enabled for the agent and builds a human with the default rig and its weights;
# Blender's bundled Rigify loads.
print(blender(
    "import bpy\n"
    "assert 'bl_ext.user_default.mpfb' in bpy.context.preferences.addons\n"
    "assert not bpy.context.preferences.view.show_splash\n"
    "from bl_ext.user_default.mpfb.services.humanservice import HumanService\n"
    "human = HumanService.create_human()\n"
    "rig = HumanService.add_builtin_rig(human, 'default', import_weights=True)\n"
    "assert rig.type == 'ARMATURE' and len(rig.data.bones) == 163, len(rig.data.bones)\n"
    "assert len(human.vertex_groups) > 150, len(human.vertex_groups)\n"
    "import addon_utils\n"
    "addon_utils.enable('rigify', default_set=True)\n"
    "bpy.ops.object.armature_human_metarig_add()\n"
    "assert bpy.context.object.type == 'ARMATURE' and len(bpy.context.object.data.bones) > 50\n"
    "print('SMOKE_OK mpfb rigify', len(human.data.vertices), len(rig.data.bones),\n"
    "      len(human.vertex_groups))\n"
))

# Blender reads the video (movie clip and sequencer) and imports the character.
print(blender(
    "import bpy\n"
    f"clip = bpy.data.movieclips.load({VIDEO!r})\n"
    "assert clip.frame_duration == 60 and tuple(clip.size) == (1920, 1080), tuple(clip.size)\n"
    "scene = bpy.context.scene\n"
    "scene.sequence_editor_create()\n"
    f"strip = scene.sequence_editor.strips.new_movie('ref', {VIDEO!r}, 1, 1)\n"
    "assert strip.frame_final_duration == 60, strip.frame_final_duration\n"
    f"bpy.ops.wm.obj_import(filepath={INPUT + '/character.obj'!r})\n"
    "names = sorted(o.name for o in bpy.context.selected_objects)\n"
    "count = sum(len(o.data.vertices) for o in bpy.context.selected_objects)\n"
    "assert len(names) == 5 and count == 16834, (names, count)\n"
    "print('SMOKE_OK blender video and obj', names)\n"
))

import cv2  # noqa: E402
import imageio.v3 as iio  # noqa: E402
import numpy as np  # noqa: E402

capture = cv2.VideoCapture(VIDEO)
frames = []
while True:
    ok, image = capture.read()
    if not ok:
        break
    frames.append(image)
assert len(frames) == 60 and frames[0].shape == (1080, 1920, 3), (len(frames), frames[0].shape)
assert sum(1 for _ in iio.imiter(VIDEO, plugin="FFMPEG")) == 60
probe = json.loads(subprocess.run(
    ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
     "stream=nb_read_frames,r_frame_rate", "-of", "json", VIDEO],
    capture_output=True, text=True, check=True).stdout)["streams"][0]
assert probe["nb_read_frames"] == "60" and probe["r_frame_rate"] == "30/1", probe
print("SMOKE_OK opencv imageio ffprobe", cv2.__version__)

import mediapipe as mp  # noqa: E402
from mediapipe.tasks.python import BaseOptions, vision  # noqa: E402

rgb = cv2.cvtColor(frames[0], cv2.COLOR_BGR2RGB)
for complexity in (0, 1, 2):
    with mp.solutions.pose.Pose(static_image_mode=True, model_complexity=complexity) as pose:
        landmarks = pose.process(rgb).pose_landmarks
    assert landmarks is not None and len(landmarks.landmark) == 33, complexity
    print("SMOKE_OK mediapipe solutions.pose", mp.__version__, "complexity", complexity)
for model in ("full", "heavy"):
    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(
            model_asset_path=f"/opt/models/mediapipe/pose_landmarker_{model}.task"),
        running_mode=vision.RunningMode.IMAGE)
    with vision.PoseLandmarker.create_from_options(options) as landmarker:
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    assert len(result.pose_landmarks) == 1 and len(result.pose_landmarks[0]) == 33, model
    print("SMOKE_OK mediapipe", mp.__version__, model)

import torch  # noqa: E402
import torchvision  # noqa: E402
from torchvision.models.detection import (  # noqa: E402
    KeypointRCNN_ResNet50_FPN_Weights, keypointrcnn_resnet50_fpn)

model = keypointrcnn_resnet50_fpn(weights=KeypointRCNN_ResNet50_FPN_Weights.COCO_V1).eval()
with torch.no_grad():
    tensor = torch.from_numpy(np.ascontiguousarray(rgb)).permute(2, 0, 1).float() / 255.0
    detections = model([tensor])[0]
assert int((detections["scores"] > 0.5).sum()) >= 1, detections["scores"][:5]
print("SMOKE_OK keypointrcnn", torch.__version__, torchvision.__version__,
      tuple(detections["keypoints"].shape))
