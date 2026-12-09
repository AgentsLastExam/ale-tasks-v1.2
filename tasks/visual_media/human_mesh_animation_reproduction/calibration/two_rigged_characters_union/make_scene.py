"""Two rigged characters in one scene: the rebuilt Task's gpt-5.6-sol run (final.blend, Z-up) plus
the gpt-6-astra run's rig and mesh, appended under an empty turned +90 degrees about X because
astra built its scene in character.obj's Y-up axes. Both rigs keep their keyframed actions and
drive their meshes through Armature modifiers (the review's build_hedge.py).
usage: blender -b sol_final.blend --python make_scene.py -- astra_final.blend out.blend"""
import math
import sys

import bpy

astra_path, out = sys.argv[sys.argv.index("--") + 1:][:2]
scene = bpy.context.scene
with bpy.data.libraries.load(astra_path, link=False) as (source, target):
    target.objects = list(source.objects)
collection = bpy.data.collections.new("SecondHypothesis")
scene.collection.children.link(collection)
frame = bpy.data.objects.new("SecondHypothesisFrame", None)
frame.rotation_euler = (math.pi / 2, 0.0, 0.0)
collection.objects.link(frame)
for obj in target.objects:
    if obj is None:
        continue
    collection.objects.link(obj)
    if obj.parent is None:
        obj.parent = frame
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SCENE_OK", sorted(o.name for o in scene.objects), scene.render.fps)
