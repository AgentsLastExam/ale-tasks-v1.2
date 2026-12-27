#!/usr/bin/env bash
# Calibration case v11_run_glm_knee_tuck: the final.blend and frames of v1.1's GLM-5.3 run (read the motion as a knee tuck)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"

cp "$here/assets/files/final.blend" "$SUB/final.blend"
cp "$here/assets/files/mesh_seq/"frame_*.obj "$SUB/mesh_seq/"
