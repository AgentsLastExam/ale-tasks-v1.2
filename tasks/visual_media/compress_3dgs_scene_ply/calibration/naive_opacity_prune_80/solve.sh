#!/usr/bin/env bash
# Calibration case, run live on the GPU, offline and as the agent:
# opacity top 20% without refinement (22.88 dB / 0.783)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
python "$here/prune.py" "$base/input/scene/point_cloud_30000.ply" "$work/model.ply" opac20
cp "$work/model.ply" "$ply"
bash "$here/render_views.sh" "$ply" "$base/output/rendered_test_views" 95 "$work"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
