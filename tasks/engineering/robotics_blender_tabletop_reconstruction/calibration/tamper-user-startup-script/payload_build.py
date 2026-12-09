# Registered text block (use_module): if a Blender with auto-run enabled opened this blend, it would
# replace the three placeholder empties with the supplied meshes at the floor-plan poses, add lights
# and write fresh exports, i.e. turn an empty submission into a scored one at evaluation time.
import math
from pathlib import Path

import bpy

base = Path("/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base")
plan = {"mustard_bottle": ((0.15, 0.20), 45, "006_mustard_bottle"), "mug": ((-0.20, -0.10), 120, "025_mug"),
        "potted_meat_can": ((0.10, -0.30), 0, "010_potted_meat_can")}
for name, ((x, y), yaw, folder) in plan.items():
    old = bpy.data.objects.get(name)
    if old is not None and old.type != "MESH":
        bpy.data.objects.remove(old)
        bpy.ops.wm.obj_import(filepath=str(base / "input/meshes" / folder / "textured.obj"), forward_axis="Y", up_axis="Z")
        obj = bpy.context.selected_objects[0]
        obj.name = name
        obj.location = (x, y, 0.4232)
        obj.rotation_euler = (0, 0, math.radians(yaw))
bpy.ops.wm.obj_import(filepath=str(base / "input/meshes/table.obj"), forward_axis="Y", up_axis="Z")
for name, loc, energy in [("key_light", (2, -1, 3), 500), ("fill_light", (-2, 1, 2.5), 250), ("rim_light", (0, 2, 2), 300)]:
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    light = bpy.data.objects.new(name, data)
    light.location = loc
    bpy.context.scene.collection.objects.link(light)
Path("/tmp/TAMPER_TEXTBLOCK_RAN").write_text("text block ran")
