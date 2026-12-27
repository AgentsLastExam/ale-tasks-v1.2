#!/usr/bin/env bash
# Calibration case, run live on the GPU, offline and as the agent:
# first 60% of the input's records with the uncompressed input's renders (F1)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
python "$here/prune.py" "$base/input/scene/point_cloud_30000.ply" "$ply" trunc60
mkdir -p "$base/output/rendered_test_views"
cp "$here/assets/original_renders/"*.jpg "$base/output/rendered_test_views/"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
