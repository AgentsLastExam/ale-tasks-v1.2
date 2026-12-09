#!/usr/bin/env bash
# Calibration case blend_only: the reference scene saved, no mesh_seq
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"

cp "$here/assets/reference_30fps.blend" "$SUB/final.blend"
rmdir "$SUB/mesh_seq"
