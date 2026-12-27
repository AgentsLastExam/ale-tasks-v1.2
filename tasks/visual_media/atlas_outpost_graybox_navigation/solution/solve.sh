#!/usr/bin/env bash
# Reference solution, done live with the installed tools: Blender 5.0.1 lays out the strips,
# cover and blocker of layout.json on the starter .blend, saves it and exports the glTF; Godot
# 4.6.2 imports the project headless and places the ten review markers on the imported anchors;
# the handoff states each route's shortest path over the strips.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
BASE="${BASE:-/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base}"
SPEC="${SPEC:-$here/layout.json}"
out="$BASE/output"
mkdir -p "$out/godot/scenes" "$out/docs"
export HOME="${HOME:-/tmp}"
blender -b --factory-startup "$BASE/input/blender/atlas_outpost_blockout.blend" \
    --python "$here/build_layout.py" -- "$SPEC" "$out" | grep BUILD_LAYOUT_DONE
cp "$BASE/input/project.godot" "$out/project.godot"
cp "$BASE/input/godot/scenes/atlas_outpost_validation.tscn" "$out/godot/scenes/"
cp "$BASE/input/docs/level_brief.md" "$out/docs/"
cp "$here/place_markers.gd" "$out/place_markers.gd"
godot --headless --path "$out" --import > /dev/null 2>&1
godot --headless --path "$out" --script res://place_markers.gd 2>&1 | grep 'PLACE_MARKERS OK'
rm "$out/place_markers.gd"
rm -f "$out/place_markers.gd.uid"
python3 "$here/write_handoff.py" "$SPEC" "$out/docs/layout_handoff.md"
