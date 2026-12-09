"""Blender 5.0.1 script: list the prefixed objects of the opened .blend as JSON.

usage: blender -b --factory-startup --disable-autoexec <file.blend> --python blend_dump.py -- <out.json>
Scripts stored in the .blend never run (--disable-autoexec). The objects are those of the active
scene's view layer, which is what the glTF exporter exports; origins are converted to glTF axes
(x, z, -y) so they compare with the glTF's node origins directly.
"""

import json
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
PREFIXES = ("TILE_", "COVER_", "BLOCKER_", "ANCHOR_")
rows = []
for obj in bpy.context.view_layer.objects:
    if not obj.name.startswith(PREFIXES):
        continue
    x, y, z = obj.matrix_world.translation
    rows.append({
        "name": obj.name,
        "type": obj.type,
        "polygons": len(obj.data.polygons) if obj.type == "MESH" else 0,
        "origin": [x, z, -y],
    })
with open(out, "w", encoding="utf-8") as f:
    json.dump({"blender": bpy.app.version_string, "filepath": bpy.data.filepath,
               "scene": bpy.context.scene.name, "objects": rows}, f)
