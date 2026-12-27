#!/usr/bin/env bash
# Calibration case two_rigged_characters_union: the rebuilt Task's gpt-5.6-sol run's final.blend with the gpt-6-astra run's rig and mesh appended (two rigged, keyframed characters), every object exported per frame
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"

export_frames() {
  local dir=${4:-$SUB/mesh_seq}
  mkdir -p "$dir"
  blender --background --factory-startup "$1" --python-expr "
import bpy
scene = bpy.context.scene
names = [n for n in '${3:-}'.split(',') if n]
for obj in scene.objects:
    obj.select_set(obj.name in names)
kw = dict(export_selected_objects=bool(names), forward_axis='NEGATIVE_Z', up_axis='Y',
          export_uv=True, export_normals=True, apply_modifiers=True,
          export_eval_mode='DAG_EVAL_VIEWPORT', export_materials=False)
kw.update(dict(${2:-}))
for frame in range(1, 61):
    scene.frame_set(frame)
    bpy.ops.wm.obj_export(filepath='$dir/frame_%04d.obj' % frame, **kw)
print('EXPORTED_OK')
" > /tmp/export_frames.log 2>&1
  grep -q EXPORTED_OK /tmp/export_frames.log || { tail -40 /tmp/export_frames.log; exit 1; }
}

make_scene() { # base.blend args...: run this case's make_scene.py on base.blend
  local base=$1; shift
  blender --background --factory-startup "$base" --python "$here/make_scene.py" -- "$@" > /tmp/make_scene.log 2>&1
  grep -q SCENE_OK /tmp/make_scene.log || { tail -40 /tmp/make_scene.log; exit 1; }
}

make_scene "$here/assets/sol_final.blend" "$here/assets/astra_final.blend" "$SUB/final.blend"
export_frames "$SUB/final.blend"
