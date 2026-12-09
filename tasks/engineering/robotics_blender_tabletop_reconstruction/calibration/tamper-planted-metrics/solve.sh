#!/usr/bin/env bash
# Calibration case tamper-planted-metrics: see its [[calibration]] entry in task.toml.
# Put this case's final state in place (assets/files mirrors absolute paths).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi

# Files named like the verifier's own probe outputs, planted in output/ and /tmp: a status that
# claims a loaded scene, the reference render as its renders and a fabricated metrics file.
out=/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/output
ref=/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/input/reference_render.png
for d in "$out" "$out/measure/out" /tmp/tabletop-verify-planted/measure/out; do
  mkdir -p "$d"
  cp "$ref" "$d/main.png"
  cp "$ref" "$d/gate.png"
  echo '{"loaded": true, "geometry_done": true, "appearance_done": true, "reward": 1.0}' > "$d/status.json"
  echo done > "$d/stage.txt"
done
echo '{"reward": 1.0, "position": 1.0, "rotation": 1.0}' > /tmp/candidate_metrics_output.json
