#!/usr/bin/env bash
# Calibration case, run live on the GPU, offline and as the agent:
# v1.1's released reference PLY (697,834 Gaussians, pruning only: 27.59 dB / 0.870) rendered live:
# too many Gaussians
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
cp "$here/assets/point_cloud_30000_compressed_reference.ply" "$ply"
bash "$here/render_views.sh" "$ply" "$base/output/rendered_test_views" 95 "$work"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
