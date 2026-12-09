#!/usr/bin/env bash
# Render the 29 holdout views of a PLY with the official render.py, as an agent would: a model
# directory <work>/render_model with cfg_args and point_cloud/iteration_30000/point_cloud.ply,
# the --eval split of input/scene, then render.py's PNGs saved as JPEGs named by the manifest.
# usage: render_views.sh <ply> <renders dir> <JPEG quality> <work dir> [render.py resolution]
set -euo pipefail
ply=$1; out=$2; quality=$3; work=$4; res=${5:--1}
base=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
m=$work/render_model; rm -rf "$m"; mkdir -p "$m/point_cloud/iteration_30000" "$out"
cp "$ply" "$m/point_cloud/iteration_30000/point_cloud.ply"
cfg="sh_degree=3, source_path='$base/input/scene', model_path='$m', images='images'"
cfg="$cfg, resolution=$res, white_background=False, data_device='cuda', eval=True"
echo "Namespace($cfg)" > "$m/cfg_args"
"$base/software/render_3dgs.sh" -m "$m" --skip_train --quiet
python - "$m/test/ours_30000/renders" "$out" "$quality" "$base/input/scene_manifest.json" <<'PY'
import json, sys
from pathlib import Path
from PIL import Image
src, out, quality = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
names = json.load(open(sys.argv[4]))["holdout_filenames"]
pngs = sorted(src.glob("*.png"))
assert len(pngs) == len(names) == 29, len(pngs)
for png, name in zip(pngs, names):  # render.py numbers the sorted test cameras
    Image.open(png).convert("RGB").save(out / name, format="JPEG", quality=quality)
print("wrote", len(names), "JPEGs at quality", quality)
PY
