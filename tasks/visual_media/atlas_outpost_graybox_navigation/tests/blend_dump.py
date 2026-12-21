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


def gltf_axes(point):
    return [point.x, point.z, -point.y]


rows = []
graph = bpy.context.evaluated_depsgraph_get()
for obj in bpy.context.view_layer.objects:
    if not obj.name.startswith(PREFIXES):
        continue
    evaluated = obj.evaluated_get(graph)
    world = evaluated.matrix_world
    triangles = []
    if evaluated.type == 'MESH':
        mesh = evaluated.data
        mesh.calc_loop_triangles()
        positions = [gltf_axes(world @ vertex.co) for vertex in mesh.vertices]
        triangles = [[positions[index] for index in face.vertices] for face in mesh.loop_triangles]
    rows.append({
        "name": obj.name,
        "type": obj.type,
        'triangles': triangles,
        "origin": gltf_axes(world.translation),
    })
with open(out, "w", encoding="utf-8") as f:
    json.dump({"blender": bpy.app.version_string, "filepath": bpy.data.filepath,
               "scene": bpy.context.scene.name, "objects": rows}, f)
