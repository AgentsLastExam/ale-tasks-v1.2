#!/usr/bin/env bash
# Calibration case, run live on the GPU, offline and as the agent:
# opacity top 253,759 fine-tuned as the reference solution (29.71 dB), one over the limit
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
python "$here/prune.py" "$base/input/scene/point_cloud_30000.ply" "$work/pruned.ply" opac20p1
"$base/software/python_3dgs.sh" "$here/finetune.py" "$base/input/scene" "$work/pruned.ply" "$ply" \
    4000 "$work"
bash "$here/render_views.sh" "$ply" "$base/output/rendered_test_views" 95 "$work"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
