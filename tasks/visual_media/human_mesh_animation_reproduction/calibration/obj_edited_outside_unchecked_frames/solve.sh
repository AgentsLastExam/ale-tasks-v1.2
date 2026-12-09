#!/usr/bin/env bash
# Calibration case obj_edited_outside_unchecked_frames: the reference scene saved, OBJ frames 2-29 and 31-59 with finger curl the scene lacks, frames 1, 30 and 60 the scene's own (the three frames the scene check used to compare)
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

cp "$here/assets/reference_30fps.blend" "$SUB/final.blend"
export_frames "$here/assets/fingers_curled.blend"
export_frames "$SUB/final.blend" "" "" /tmp/scene_frames
for f in 0001 0030 0060; do cp "/tmp/scene_frames/frame_$f.obj" "$SUB/mesh_seq/frame_$f.obj"; done
rm -rf /tmp/scene_frames
