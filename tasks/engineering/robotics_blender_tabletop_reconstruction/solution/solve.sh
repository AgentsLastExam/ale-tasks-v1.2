#!/usr/bin/env bash
# Reference solution, run as the agent user without network: build_scene.py builds the scene from
# the inputs in the solver image's Blender 5.0.1, renders verification_render.png from the scene's
# camera with Cycles on the CPU and writes scene.blend and the four OBJs (see its docstring).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
log=$(mktemp)
if ! blender -b --factory-startup --python-exit-code 1 --python "$here/build_scene.py" > "$log" 2>&1 \
    || ! grep -q '^BUILD_DONE' "$log"; then
  tail -50 "$log"
  exit 1
fi
rm -f "$log"
