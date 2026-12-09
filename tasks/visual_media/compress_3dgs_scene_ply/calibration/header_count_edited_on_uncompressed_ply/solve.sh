#!/usr/bin/env bash
# Calibration case, run live on the GPU, offline and as the agent:
# the whole input with its header count edited to 761,274 and the input's renders (F1, E9): the
# body holds 1,268,790 records
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
python "$here/prune.py" "$base/input/scene/point_cloud_30000.ply" "$ply" header_count:761274
mkdir -p "$base/output/rendered_test_views"
cp "$here/assets/original_renders/"*.jpg "$base/output/rendered_test_views/"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
