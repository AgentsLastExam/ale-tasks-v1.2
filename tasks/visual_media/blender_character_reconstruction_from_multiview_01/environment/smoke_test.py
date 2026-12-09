"""Build smoke test, run by Blender as the agent: OBJ and GLB round trips and an EEVEE and a
Workbench render with no display, all through the paths the agent uses."""
import os
import sys

import bpy

out = os.path.join(os.environ["HOME"], "smoke")
os.makedirs(out)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_monkey_add()
bpy.ops.wm.obj_export(filepath=f"{out}/m.obj")
bpy.ops.export_scene.gltf(filepath=f"{out}/m.glb", export_format="GLB")
bpy.ops.wm.save_as_mainfile(filepath=f"{out}/m.blend")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=f"{out}/m.obj")
bpy.ops.import_scene.gltf(filepath=f"{out}/m.glb")
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert len(meshes) == 2, meshes
scene = bpy.context.scene
camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(camera)
camera.location = (0, -6, 0)
camera.rotation_euler = (1.5708, 0, 0)
scene.camera = camera
scene.render.resolution_x = scene.render.resolution_y = 64
for engine in ("BLENDER_EEVEE", "BLENDER_WORKBENCH"):
    scene.render.engine = engine
    scene.render.filepath = f"{out}/{engine}.png"
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(f"{out}/{engine}.png")
    pixels = list(image.pixels)
    assert max(pixels) - min(pixels) > 0.05, engine  # the monkey shows against the background
print("SMOKE_OK")
sys.stdout.flush()
