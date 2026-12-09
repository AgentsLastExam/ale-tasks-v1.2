"""The reference scene plus a second pair of lower legs and feet: a copy of the body keeping only
the vertices weighted at least half to the lowerleg, foot and toe bones, skinned to the same rig
(so it lies on the original's lower legs in every frame).
usage: blender -b reference_30fps.blend --python make_scene.py -- out.blend"""
import sys

import bmesh
import bpy

out = sys.argv[sys.argv.index("--") + 1]
body = bpy.data.objects["Human"]
extra = body.copy()
extra.data = body.data.copy()
extra.name = "Human.extra_lower_legs"
for collection in body.users_collection:
    collection.objects.link(extra)
groups = {g.index for g in extra.vertex_groups if g.name.startswith(("lowerleg", "foot", "toe"))}
mesh = bmesh.new()
mesh.from_mesh(extra.data)
deform = mesh.verts.layers.deform.active
drop = [v for v in mesh.verts if sum(w for g, w in v[deform].items() if g in groups) < 0.5]
bmesh.ops.delete(mesh, geom=drop, context="VERTS")
mesh.to_mesh(extra.data)
print("KEPT", len(extra.data.vertices), "of", len(body.data.vertices))
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SCENE_OK")
