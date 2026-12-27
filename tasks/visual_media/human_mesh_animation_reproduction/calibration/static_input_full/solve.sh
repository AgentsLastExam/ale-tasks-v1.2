#!/usr/bin/env bash
# Calibration case static_input_full: character.obj copied to all 60 frames, empty scene: no rig, no motion; the frame score alone is 0
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"


# An empty Blender scene, saved by Blender 5.0.1.
blender --background --factory-startup --python-expr "
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.save_as_mainfile(filepath='$SUB/final.blend')
" > /tmp/empty_scene.log 2>&1
test -s "$SUB/final.blend"
for f in $(seq -f %04g 1 60); do cp "$BASE/input/character.obj" "$SUB/mesh_seq/frame_$f.obj"; done
