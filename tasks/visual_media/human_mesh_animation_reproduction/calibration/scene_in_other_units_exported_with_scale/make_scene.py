"""The reference scene built in centimetres: every top-level object under an empty scaled 100, the
scene's length unit set to centimetres; exported with Scale 0.01, its OBJ frames equal the
reference's in metres.
usage: blender -b reference_30fps.blend --python make_scene.py -- out.blend"""
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene
units = bpy.data.objects.new("Centimetres", None)
scene.collection.objects.link(units)
units.scale = (100.0, 100.0, 100.0)
for obj in list(scene.objects):
    if obj.parent is None and obj is not units:
        obj.parent = units
scene.unit_settings.scale_length = 0.01
scene.unit_settings.length_unit = "CENTIMETERS"
bpy.context.view_layer.update()
print("BODY_DIMENSIONS", tuple(round(d, 3) for d in bpy.data.objects["Human"].dimensions))
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SCENE_OK")
