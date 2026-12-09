#!/usr/bin/env bash
# Calibration case, run live on the GPU, offline and as the agent:
# R16's ranking (opacity x mean scale) top 253,758 fine-tuned as the reference solution (29.08 dB
# / 0.888); a different selection that is also valid
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
ply=$base/output/point_cloud_30000_compressed.ply
work=$(mktemp -d)
python "$here/prune.py" "$base/input/scene/point_cloud_30000.ply" "$work/pruned.ply" luna20
"$base/software/python_3dgs.sh" "$here/finetune.py" "$base/input/scene" "$work/pruned.ply" "$ply" \
    4000 "$work"
bash "$here/render_views.sh" "$ply" "$base/output/rendered_test_views" 95 "$work"
python "$here/write_reports.py" "$base/output"
rm -rf "$work"
