#!/usr/bin/env bash
# Calibration case hair_only_static: only the hair object at rest in all 60 frames, as the v1.1 gpt-5.6-luna run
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
python "$here/extract_object.py" "$BASE/input/character.obj" Human.short01 "$SUB/mesh_seq"
