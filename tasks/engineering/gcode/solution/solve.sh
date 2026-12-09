#!/usr/bin/env bash
# Reference solution, run live: the auditor's independent heightmap drop-cutter (no expert
# FreeCAD project exists; the expert stock is a PowerMill simulation, so 1.0 is unreachable).
# FreeCAD tessellates the Job's two models, gen_dropcutter.py turns their upper envelope into a
# 3 mm flat end-mill raster in X and Y (tool 91) and a 2 mm ball-end rest raster (tool 96), and
# FreeCAD saves both as Custom operations in output/machining.FCStd with 10 mm holder overhang.
# Feeds go in as FreeCAD's mm/s and the controllers get spindle speeds (see build_project.FCMacro).
# The public preview then replays it as the agent would.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
export BASE=/media/user/data/agenthle/engineering/gcode/125162_319
export DROPCUTTER=$HOME/dropcutter
mkdir -p "$DROPCUTTER"
xvfb-run -a freecad -u "$DROPCUTTER/export.cfg" "$here/export_meshes.FCMacro" > "$DROPCUTTER/export.log" 2>&1 \
    || { cat "$DROPCUTTER/export.log" >&2; exit 1; }
# The auditor's programs dcflat4.ngc and dcball3.ngc (v1.1 reward 0.96752 together), byte for byte.
python3 "$here/gen_dropcutter.py" "$DROPCUTTER/flat.ngc" --meshes "$DROPCUTTER"
python3 "$here/gen_dropcutter.py" "$DROPCUTTER/ball.ngc" --meshes "$DROPCUTTER" --ball --radius 1.0 \
    --cut 6.32 --shank-radius 1.0 --allow 0.04 --margin 0.15 --step 0.5 --rest-flat-radius 1.5
sha256sum "$DROPCUTTER/flat.ngc" "$DROPCUTTER/ball.ngc"
xvfb-run -a freecad -u "$DROPCUTTER/build.cfg" "$here/build_project.FCMacro" > "$DROPCUTTER/build.log" 2>&1 \
    || { cat "$DROPCUTTER/build.log" >&2; exit 1; }
python3 "$BASE/software/preview_stock.py" "$BASE/output/machining.FCStd" "$DROPCUTTER/preview" \
    --config "$BASE/software/preview.json"
