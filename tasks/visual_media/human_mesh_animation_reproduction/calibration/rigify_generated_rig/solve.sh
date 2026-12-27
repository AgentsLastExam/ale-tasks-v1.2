#!/usr/bin/env bash
# Calibration case rigify_generated_rig: the reference motion on a rig Rigify generates from the reference rig's bones (super_finger fingers with expression drivers, super_copy elsewhere), frames exported with Python auto-execution on
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"

make_scene() { # base.blend args...: run this case's make_scene.py on base.blend
  local base=$1; shift
  blender --background --factory-startup "$base" --python "$here/make_scene.py" -- "$@" > /tmp/make_scene.log 2>&1
  grep -q SCENE_OK /tmp/make_scene.log || { tail -40 /tmp/make_scene.log; exit 1; }
}

make_scene "$here/assets/reference_30fps.blend" "$SUB/final.blend"
# Exported with auto-execution on, as in a session that allows Python drivers; the evaluator
# opens the file with it off.
blender --background --factory-startup --enable-autoexec "$SUB/final.blend" --python-expr "
import bpy
scene = bpy.context.scene
for frame in range(1, 61):
    scene.frame_set(frame)
    bpy.ops.wm.obj_export(filepath='$SUB/mesh_seq/frame_%04d.obj' % frame, forward_axis='NEGATIVE_Z',
                          up_axis='Y', apply_modifiers=True, export_eval_mode='DAG_EVAL_VIEWPORT',
                          export_materials=False)
print('EXPORTED_OK')
" > /tmp/export_frames.log 2>&1
grep -q EXPORTED_OK /tmp/export_frames.log || { tail -40 /tmp/export_frames.log; exit 1; }
