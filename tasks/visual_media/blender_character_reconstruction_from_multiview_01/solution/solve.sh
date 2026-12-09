#!/usr/bin/env bash
# Reference solution, run as the agent user without network: the solver image's Blender 5.0.1
# imports the hidden reference mesh (assets/, v1.1's reference OBJ) with its default OBJ
# importer, which stands it upright in the guide's frame, saves final.blend, and exports the GLB
# and the OBJ with Blender's default axes, as the instruction says; a short report goes beside
# them. It shows that the verifier gives the reference model, delivered the instructed way, full
# credit and that the image writes every deliverable offline; modelling the character from the
# views is what only an agent run shows.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01/base/output/submission
work=$(mktemp -d)
mkdir -p "$out"
cat > "$work/deliver.py" <<'PY'
import sys
from pathlib import Path

import bpy

source, out = sys.argv[sys.argv.index("--") + 1:]
out = Path(out)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=source)
character = bpy.context.selected_objects[0]
character.name = "Character"
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "final.blend"))
bpy.ops.export_scene.gltf(filepath=str(out / "reconstructed_character.glb"), export_format="GLB",
                          use_selection=True)
bpy.ops.wm.obj_export(filepath=str(out / "reconstructed_character.obj"),
                      export_selected_objects=True, export_materials=False)
PY
blender -b --factory-startup --python-exit-code 1 --python "$work/deliver.py" -- \
    "$here/assets/reconstructed_character.obj" "$out" > "$work/blender.log" 2>&1 \
    || { cat "$work/blender.log"; exit 1; }
cat > "$out/modeling_report.md" <<'MD'
# Modeling report

One mesh, `Character`, standing on Z = 0 in Blender's world: +Z up, facing -Y, centred on the
Z axis, 10.0 units tall, inside the guide's bounding box.

- `final.blend`: the scene with the character, transforms applied.
- `reconstructed_character.glb`: glTF export of the character (+Y up in the file, as glTF requires).
- `reconstructed_character.obj`: OBJ export with Blender's default axes (forward -Z, up +Y).
MD
rm -rf "$work"
