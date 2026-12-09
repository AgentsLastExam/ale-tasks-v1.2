"""The reference scene with every Armature modifier on in the viewport and off for render (the
camera icon off), exported with the default Properties: Viewport.
usage: blender -b reference_30fps.blend --python make_scene.py -- out.blend"""
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
changed = []
for obj in bpy.context.scene.objects:
    for modifier in getattr(obj, "modifiers", []):
        if modifier.type == "ARMATURE":
            modifier.show_viewport = True
            modifier.show_render = False
            changed.append(obj.name)
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SCENE_OK", changed)
