#!/usr/bin/env bash
# Calibration case run_astra_high_y_up_scene: the final.blend and frames of the rebuilt Task's gpt-6-astra high run (run 32cce3fd), whose scene is built in character.obj's Y-up axes
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
SUB=$BASE/output/submission
mkdir -p "$SUB/mesh_seq"

cp "$here/assets/files/final.blend" "$SUB/final.blend"
cp "$here/assets/files/mesh_seq/"* "$SUB/mesh_seq/"
