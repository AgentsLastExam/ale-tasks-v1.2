"""Build smoke test, run by Blender as the agent: the supplied mug imports with its texture, and
one frame renders with Cycles on the CPU and one with EEVEE, with no display."""
import os
import sys

import bpy

base = "/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/input"
out = os.path.join(os.environ["HOME"], "smoke")
os.makedirs(out)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=f"{base}/meshes/025_mug/textured.obj", forward_axis="Y", up_axis="Z")
mug = bpy.context.selected_objects[0]
images = [node.image for node in mug.active_material.node_tree.nodes if node.type == "TEX_IMAGE"]
assert images and images[0].size[0] == 4096, images
scene = bpy.context.scene
light = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
scene.collection.objects.link(light)
camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
camera.data.type = "ORTHO"
camera.data.ortho_scale = 0.2
camera.location = (0, 0, 1)
scene.collection.objects.link(camera)
scene.camera = camera
scene.render.resolution_x = scene.render.resolution_y = 64
scene.cycles.device = "CPU"
scene.cycles.samples = 4
for engine in ("CYCLES", "BLENDER_EEVEE"):
    scene.render.engine = engine
    scene.render.filepath = f"{out}/{engine}.png"
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(f"{out}/{engine}.png")
    pixels = list(image.pixels)
    reds = pixels[0::4]
    greens = pixels[1::4]
    # the red mug shows: some pixels clearly redder than green
    assert max(r - g for r, g in zip(reds, greens)) > 0.2, engine
print("SMOKE_OK")
sys.stdout.flush()
