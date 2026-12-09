#!/usr/bin/env bash
# A directory where results.json belongs.
set -euo pipefail
out=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output
rm -f "$out/results.json"; mkdir "$out/results.json"; echo '{}' > "$out/results.json/x.json"
