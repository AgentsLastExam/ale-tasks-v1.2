#!/usr/bin/env bash
# Calibration case reference_body_faces_reversed: the body-only export with the order of its face lines reversed: the same surface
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
export_frames "$SUB/final.blend" "" Human
python - "$SUB/mesh_seq" <<'PY'
import sys
from pathlib import Path
for path in Path(sys.argv[1]).glob("frame_*.obj"):
    lines = path.read_text().splitlines()
    faces = iter([l for l in lines if l.startswith("f ")][::-1])
    path.write_text("\n".join(next(faces) if l.startswith("f ") else l for l in lines) + "\n")
PY
