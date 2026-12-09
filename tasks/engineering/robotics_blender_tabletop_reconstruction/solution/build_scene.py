"""Reference solution: build the tabletop scene from the inputs in Blender 5.0.1 (background).

    blender -b --factory-startup --python-exit-code 1 --python build_scene.py -- [OPTIONS.json]

Everything comes from the agent-visible inputs:
- the supplied meshes imported as stored (z-up metres: forward Y, up Z), the table where its
  file puts it (centred, top at z 0.42), each prop at its floor-plan x, y resting on the tabletop
  (bottom at z 0.42), turned to the yaw read from reference_render.png (45, 120, 0 degrees) and
  textured with its scan texture by the importer;
- the look matched to reference_render.png: an orthographic top camera at (0, 0, 2) with scale
  2.2 (the reference's framing: the 0.8 m table is 698 px of 1920), three area lights (key, fill
  and rim from the lower right, upper left and the back, 700, 250 and 100 W: the reference's
  tabletop brightness and each prop's main shadow up and to the left; the hidden v1.1 blend's
  500/250/300 W give the same brightness but a second, southward shadow lobe the reference does
  not show), a pale grey world, a dark grey floor, and a
  procedural wood (wave rings) whose colours were fitted to the reference tabletop;
- scene.blend, verification_render.png from the scene's camera, and the four OBJs written z-up
  in metres (Up Z, Forward Y) with their materials.

OPTIONS (JSON, all optional) produce the calibration variants; the defaults are the reference.
"""

import json
import math
import shutil
import sys
from pathlib import Path

import bpy

BASE = Path("/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OPT = json.loads(Path(argv[0]).read_text()) if argv else {}
INPUT = Path(OPT.get("input", BASE / "input"))
OUT = Path(OPT.get("output", BASE / "output"))
OUT.mkdir(parents=True, exist_ok=True)

PLAN = {"mustard_bottle": (0.15, 0.20), "mug": (-0.20, -0.10), "potted_meat_can": (0.10, -0.30)}
PLAN.update({k: tuple(v) for k, v in OPT.get("positions", {}).items()})
YAW = {"mustard_bottle": 45.0, "mug": 120.0, "potted_meat_can": 0.0}
YAW.update(OPT.get("yaw", {}))
MESH = {"mustard_bottle": "006_mustard_bottle", "mug": "025_mug", "potted_meat_can": "010_potted_meat_can"}
WOOD = {"map_scale": [1.0, 0.14, 0.0], "scale": 28.0, "distortion": 6.0, "detail": 1.0,
        "detail_scale": 0.4, "dark_pos": 0.0, "light_pos": 0.65,
        "dark": [0.223, 0.12, 0.052], "light": [0.595, 0.355, 0.172], "roughness": 0.6}
WOOD.update(OPT.get("wood", {}))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = OPT.get("engine", "CYCLES")
scene.cycles.device = "CPU"
scene.cycles.samples = OPT.get("samples", 64)
scene.cycles.use_denoising = True
scene.eevee.taa_render_samples = OPT.get("eevee_samples", 64)
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.resolution_percentage = OPT.get("percent", 100)
scene.view_settings.view_transform = OPT.get("view_transform", "AgX")

world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes["Background"]
background.inputs[0].default_value = (*OPT.get("world_color", [0.85, 0.85, 0.85]), 1.0)
background.inputs[1].default_value = OPT.get("world_strength", 1.0)

if OPT.get("floor", True):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "floor"
    floor.scale = (3, 3, 1)
    material = bpy.data.materials.new("floor_mat")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.35, 0.35, 0.38, 1)
    bsdf.inputs["Roughness"].default_value = 0.9
    floor.data.materials.append(material)


def wood_material():
    material = bpy.data.materials.new("table_wood")
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = nodes["Principled BSDF"]
    if OPT.get("table_flat"):
        bsdf.inputs["Base Color"].default_value = (*OPT["table_flat"], 1)
    else:
        coords = nodes.new("ShaderNodeNewGeometry")  # world position: the same grain on any table mesh
        mapping = nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = WOOD["map_scale"]
        wave = nodes.new("ShaderNodeTexWave")
        wave.wave_type = "RINGS"
        wave.rings_direction = "SPHERICAL"
        wave.inputs["Scale"].default_value = WOOD["scale"]
        wave.inputs["Distortion"].default_value = WOOD["distortion"]
        wave.inputs["Detail"].default_value = WOOD["detail"]
        wave.inputs["Detail Scale"].default_value = WOOD["detail_scale"]
        ramp = nodes.new("ShaderNodeValToRGB")
        elements = ramp.color_ramp.elements
        elements[0].position, elements[0].color = WOOD["dark_pos"], (*WOOD["dark"], 1)
        elements[1].position, elements[1].color = WOOD["light_pos"], (*WOOD["light"], 1)
        links.new(coords.outputs["Position"], mapping.inputs["Vector"])
        links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
        links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = WOOD["roughness"]
    return material


tables = []
if OPT.get("table", "obj") == "obj":
    bpy.ops.wm.obj_import(filepath=str(INPUT / "meshes/table.obj"), forward_axis="Y", up_axis="Z")
    table = bpy.context.selected_objects[0]
    table.name = "table"
    tables.append(table)
else:  # the same table built from boxes: a top and four legs
    for name, location, size in [("table_top", (0, 0, 0.40), (0.8, 1.2, 0.04))] + [
            (f"table_leg_{i}", (x, y, 0.19), (0.05, 0.05, 0.38))
            for i, (x, y) in enumerate([(-0.35, -0.55), (0.35, -0.55), (-0.35, 0.55), (0.35, 0.55)])]:
        bpy.ops.mesh.primitive_cube_add(size=1, location=location)
        part = bpy.context.active_object
        part.name = name
        part.scale = size
        tables.append(part)
wood = wood_material()
for part in tables:
    part.data.materials.clear()
    part.data.materials.append(wood)

objects = {}
for name, folder in MESH.items():
    axes = {} if OPT.get("default_axes") else {"forward_axis": "Y", "up_axis": "Z"}
    bpy.ops.wm.obj_import(filepath=str(INPUT / "meshes" / folder / "textured.obj"), **axes)
    obj = bpy.context.selected_objects[0]
    obj.name = name
    if name in OPT.get("scale", {}):
        obj.scale = [OPT["scale"][name]] * 3
    if OPT.get("spec_materials"):  # v1.1's hidden values typed into the importer's shader
        rough, metal = {"mustard_bottle": (0.4, 0.0), "mug": (0.3, 0.1), "potted_meat_can": (0.5, 0.3)}[name]
        shader = next(n for n in obj.active_material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Roughness"].default_value = rough
        shader.inputs["Metallic"].default_value = metal
    obj.data.name = name
    smooth = OPT.get("smooth", False)
    for polygon in obj.data.polygons:
        polygon.use_smooth = smooth
    lowest = min(vertex.co.z for vertex in obj.data.vertices)
    z_mode = OPT.get("z_mode", "rest")
    z = {"rest": 0.42 - lowest, "plan": 0.44, "origin_on_table": 0.42}[z_mode]
    obj.location = (*PLAN[name], z)
    if OPT.get("default_axes"):
        pass  # keep the importer's rotation (90 degrees about X): the scan lies on its side
    elif OPT.get("quaternion"):
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (math.cos(math.radians(YAW[name]) / 2), 0, 0, math.sin(math.radians(YAW[name]) / 2))
    else:
        obj.rotation_euler = (0, 0, math.radians(YAW[name]))
    if name in OPT.get("decimate", {}):
        modifier = obj.modifiers.new("decimate", "DECIMATE")
        modifier.ratio = OPT["decimate"][name]
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier="decimate")
    objects[name] = obj

if OPT.get("apply_transforms"):
    bpy.context.view_layer.update()
    for obj in list(objects.values()):
        obj.data.transform(obj.matrix_world.copy())
        obj.matrix_world.identity()

LIGHTS = {
    "reference": [("key_light", (2, -1, 3), 700, 1.5), ("fill_light", (-2, 1, 2.5), 250, 2.0),
                  ("rim_light", (0, 2, 2), 100, 1.2)],
    "spec": [("key_light", (2, -1, 3), 200, 1.0), ("fill_light", (-2, 1, 2.5), 80, 1.5),
             ("rim_light", (0, 2, 2), 120, 0.8)],
}
lights = OPT.get("lights", "reference")
if "light_rig" in OPT:
    LIGHTS["custom"] = [tuple(entry) for entry in OPT["light_rig"]]
    lights = "custom"
if lights in LIGHTS:
    for name, location, energy, size, *aim in LIGHTS[lights]:
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy * OPT.get("light_scale", 1.0)
        data.size = size
        light = bpy.data.objects.new(name, data)
        light.location = location
        scene.collection.objects.link(light)
        if OPT.get("light_aim") or (aim and aim[0]):
            constraint = light.constraints.new("TRACK_TO")
            constraint.target = tables[0]
            constraint.track_axis = "TRACK_NEGATIVE_Z"
            constraint.up_axis = "UP_Y"
elif lights == "sun":
    data = bpy.data.lights.new("sun", "SUN")
    data.energy = OPT.get("sun_energy", 3.0)
    data.angle = math.radians(OPT.get("sun_angle", 20))
    sun = bpy.data.objects.new("sun", data)
    sun.rotation_euler = [math.radians(a) for a in OPT.get("sun_rotation", [35, 0, 63])]
    scene.collection.objects.link(sun)

camera_data = bpy.data.cameras.new("cam_verify")
camera_data.type = "ORTHO"
camera_data.ortho_scale = OPT.get("camera_scale", 2.2)
camera = bpy.data.objects.new("cam_verify", camera_data)
camera.location = (0, 0, 2)
scene.collection.objects.link(camera)
scene.camera = camera

if OPT.get("readme_text"):
    note = bpy.data.texts.new("README_reconstruction")
    note.write("Tabletop reconstruction notes\nz-up, 1 BU = 1 m; props at the floor-plan x, y resting on the 0.42 m top;\n"
               "yaw 45/120/0 deg read from reference_render.png; camera ortho 2.2 to match its framing.\n")

# Textures: the importer links them by absolute path under input/; variants copy them into
# output/ and link them relatively or absolutely, or pack them into the blend.
textures = OPT.get("textures", "input")
if textures != "input":
    (OUT / "textures").mkdir(exist_ok=True)
    for image in bpy.data.images:
        if image.source != "FILE" or not image.filepath:
            continue
        source = Path(bpy.path.abspath(image.filepath))
        folder = source.parent.name
        if textures == "packed":
            image.pack()
            continue
        target = OUT / "textures" / f"{folder}_{source.name}"
        shutil.copyfile(source, target)
        image.filepath = str(target) if textures == "output_absolute" else f"//textures/{target.name}"
        image.reload()

scene.render.filepath = str(OUT / "verification_render.png")
scene.render.image_settings.file_format = "PNG"
if OPT.get("render", True):
    bpy.ops.render.render(write_still=True)
if OPT.get("only_render"):
    if OPT.get("hide_props_render"):
        for obj in objects.values():
            obj.hide_render = True
        scene.render.filepath = str(OUT / "noprops.png")
        bpy.ops.render.render(write_still=True)
    print("BUILD_DONE", OUT)
    sys.exit(0)

export = OPT.get("export", {})
axes = {} if OPT.get("export_default_axes") else {"forward_axis": "Y", "up_axis": "Z"}
for name, obj in objects.items():
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.obj_export(filepath=str(OUT / f"{name}.obj"), export_selected_objects=True,
                          **axes, export_materials=export.get("materials", True),
                          export_triangulated_mesh=export.get("triangulate", False), path_mode="ABSOLUTE")
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.wm.obj_export(filepath=str(OUT / "full_scene.obj"), export_selected_objects=False,
                      **axes, export_materials=export.get("materials", True),
                      export_triangulated_mesh=export.get("triangulate", False), path_mode="ABSOLUTE")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "scene.blend"))
print("BUILD_DONE", OUT)
