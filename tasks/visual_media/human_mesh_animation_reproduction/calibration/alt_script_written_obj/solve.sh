#!/usr/bin/env bash
# Calibration case alt_script_written_obj: frames written by a script of the agent's own from the evaluated meshes (v and f lines only)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"

cp "$here/assets/reference_30fps.blend" "$SUB/final.blend"
blender --background --factory-startup "$SUB/final.blend" --python "$here/write_obj.py" -- "$SUB/mesh_seq" > /tmp/write_obj.log 2>&1
grep -q WRITTEN_OK /tmp/write_obj.log
