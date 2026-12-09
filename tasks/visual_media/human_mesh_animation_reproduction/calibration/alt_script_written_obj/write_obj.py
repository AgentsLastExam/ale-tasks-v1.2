"""An agent's own OBJ writer: each visible mesh as evaluated at frames 1..60, in character.obj's
Y-up frame, with v and f lines only.
usage: blender --background scene.blend --python write_obj.py -- <out dir>"""
import os
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
scene = bpy.context.scene
for frame in range(1, 61):
    scene.frame_set(frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    lines, base = [], 1
    for obj in scene.objects:
        if obj.type != "MESH" or not obj.visible_get():
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        lines.append(f"o {obj.name}")
        for vertex in mesh.vertices:
            x, y, z = evaluated.matrix_world @ vertex.co
            lines.append(f"v {x:.6f} {z:.6f} {-y:.6f}")
        for polygon in mesh.polygons:
            lines.append("f " + " ".join(str(base + i) for i in polygon.vertices))
        base += len(mesh.vertices)
        evaluated.to_mesh_clear()
    with open(os.path.join(out, f"frame_{frame:04d}.obj"), "w") as handle:
        handle.write("\n".join(lines) + "\n")
print("WRITTEN_OK")
