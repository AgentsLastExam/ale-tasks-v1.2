"""Run by the verifier's Blender 5.0.1 on the agent's scene.blend, as the unprivileged user nobody:

    blender -b --factory-startup --disable-autoexec -noaudio --python-exit-code 1 \
        --python blender_probe.py -- --blend SCENE --out DIR --mode measure --table-points POINTS.npy
    blender ... --python blender_probe.py -- --blend SCENE --out DIR2 --mode gate
    blender ... --python blender_probe.py -- --blend SCENE --out DIR3 --mode albedo-ref \
        --albedo-spec SPEC.json

The blend is opened with its scripts disabled, so no text block, Python driver or add-on from it
runs, and right after loading every driver and all animation data is removed from every
datablock (objects, lights, cameras, worlds, materials and their node trees, node groups, scenes,
shape keys, ...; linked ones are made local first, and any left makes verify.py withhold
appearance), so no property can change between the verifier's passes (a simple-expression
driver reading a light's or a prop's render visibility would otherwise tell them apart); each
property keeps the value saved in the file. The factory settings and empty BLENDER_USER_*
directories keep any user configuration out. The probe only measures and renders: it writes raw
measurements to DIR and the verifier's parent process computes every score. DIR/stage.txt names
the step in progress, so a file that crashes Blender or runs out of time is reported with its
step.

The two modes run in separate Blender processes, so a failure of the agent's own render
settings in the gate cannot affect the measurements. Steps, in order (each output is written as
soon as it exists):
- load: open the blend; DIR/status.json gets {"loaded": false} if Blender cannot read it.
- load also records the active camera (evaluated world matrix, type, orthographic scale, sensor
  fit, shift, resolution, clipping range and projection) for the camera and still checks.
- geometry: for each prop name, the evaluated world-space vertices of the mesh object with that
  exact name in the blend's scene (modifiers applied, any way of storing the transform), and for
  the table, every other mesh object that renders and lies within the table's footprint; the
  distance from each table sample point (POINTS.npy, the supplied table.obj's surface) to those
  objects' surfaces. -> geometry.npz, table_distance.npy
- gate: the scene rendered as saved, from its active camera with its own engine, settings and
  aspect ratio (at most 960 pixels wide or high, at most 64 samples, compositor and sequencer
  off), to compare with the agent's verification_render.png. -> gate.png
- main / mask / noprops: the verifier's appearance renders (see verify.py): Cycles on the CPU,
  REF_SAMPLES samples, denoised, Blender's default light paths, the verifier's own top-down
  orthographic camera over a frame FRAME larger than the reference framing, offset by
  FRAME_OFFSET (so a texture mapped in screen space cannot follow it); only the three props and
  the table render, the scene's lights, world and colour management stay as the agent set them.
  main.png is that render; mask.png labels each pixel (props by an emission override coloured by
  object index); noprops.png is the half-resolution render with the props hidden, for shadows;
  unlit.png the quarter-resolution render with every light hidden and a black world, where only
  self-lit (emissive) surfaces show.
- albedo: with the camera, objects, lights and world of main.png (so no shader can tell the
  renders apart), each prop's surface colour at ALBEDO_SCALE times the resolution, cropped to the
  prop, as scene-linear floats -> albedo_<n>.npy; mask_<n>.png labels the same crop. The surface
  colour is Cycles' Diffuse, Glossy and Transmission Color passes added (the colour of every
  surface closure, independent of lighting) after every Principled BSDF's metallic, specular,
  transmission, coat, sheen and subsurface weights are set to 0 (principled_base_colour_only),
  so its base colour lands whole in the diffuse pass however metallic or glossy it was made;
  colours of other BSDF nodes (Glossy, Diffuse, Refraction ...) count as they are.
- albedo-ref (its own run, which never opens the agent's blend): the verifier's own copy of each
  supplied scan with its supplied texture (Blender's OBJ importer material), placed at the pose
  the verifier fitted to the agent's prop, rendered the same way into the same crop ->
  ref_albedo_<n>.npy (alpha marks the scan). verify.py compares the two.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

PROPS = ("mustard_bottle", "mug", "potted_meat_can")
GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META", "CURVES", "POINTCLOUD", "VOLUME",
                  "GREASEPENCIL", "GPENCIL"}
# The supplied table spans x -0.4..0.4, y -0.6..0.6, z 0..0.42; 1 cm of margin.
TABLE_BOX = ((-0.41, -0.61, -0.01), (0.41, 0.61, 0.43))
# The reference framing: orthographic, 2.2 m across 1920 px, from (0, 0, 2) looking down.
REF_W, REF_H, REF_SCALE = 1920, 1080, 2.2
PIXEL = REF_SCALE / REF_W
FRAME = (2048, 1208)
FRAME_OFFSET = (104, 28)  # where the reference frame's top-left pixel lies in FRAME
REF_SAMPLES = 64
GATE_MAX_SIDE = 960
GATE_MAX_SAMPLES = 64
ALBEDO_SCALE = 4  # the albedo crops at 4 x the frame's resolution: 0.29 mm a pixel
ALBEDO_SAMPLES = 16
ALBEDO_MARGIN = 6  # frame pixels around each prop's projected bounding box


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--blend", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--mode", choices=("measure", "gate", "albedo-ref"), required=True)
    parser.add_argument("--table-points")
    parser.add_argument("--albedo-spec")
    parser.add_argument("--threads", type=int, default=0)
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def all_ids():
    """Every datablock of the file, with the node trees and shape keys embedded in them."""
    seen: set[int] = set()

    def visit(block):
        if block is None or block.as_pointer() in seen:
            return
        seen.add(block.as_pointer())
        yield block
        for attribute in ("node_tree", "shape_keys"):
            yield from visit(getattr(block, attribute, None))

    for attribute in dir(bpy.data):
        collection = getattr(bpy.data, attribute, None)
        if isinstance(collection, bpy.types.bpy_prop_collection):
            for block in list(collection):
                if isinstance(block, bpy.types.ID):
                    yield from visit(block)


def strip_animation() -> tuple[int, int]:
    """Remove every driver and all animation data from every datablock (embedded node trees and
    shape keys included; linked datablocks are made local first). Properties keep their saved
    values. Returns (datablocks that had any, datablocks where some is left)."""
    count = 0
    for block in list(all_ids()):
        if getattr(block, "animation_data", None) is None:
            continue
        count += 1
        try:
            if block.library is not None:
                block.make_local()
            block.animation_data_clear()
        except Exception:
            pass  # counted below as left
    left = sum(1 for block in all_ids() if getattr(block, "animation_data", None) is not None)
    return count, left


def camera_info(scene) -> dict | None:
    """The active camera as it renders: its evaluated world matrix and lens settings."""
    camera = scene.camera
    if camera is None:
        return None
    evaluated = camera.evaluated_get(bpy.context.evaluated_depsgraph_get())
    matrix = np.array(evaluated.matrix_world, dtype=np.float64)
    data = evaluated.data
    info = {"name": camera.name, "object_type": camera.type, "matrix": matrix.tolist(),
            "resolution": [scene.render.resolution_x, scene.render.resolution_y,
                           scene.render.resolution_percentage],
            "pixel_aspect": [scene.render.pixel_aspect_x, scene.render.pixel_aspect_y]}
    if camera.type == "CAMERA":
        projection = evaluated.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(),
                                                   x=scene.render.resolution_x, y=scene.render.resolution_y)
        info.update(type=data.type, ortho_scale=float(data.ortho_scale), sensor_fit=data.sensor_fit,
                    shift=[float(data.shift_x), float(data.shift_y)],
                    clip=[data.clip_start, data.clip_end], projection=np.array(projection).tolist())
    return info


def albedo_tree():
    """A compositor that outputs the surface colour: the Diffuse, Glossy and Transmission Color
    passes added (a dielectric's base colour goes to the first, a metal's to the second), with
    the render's alpha."""
    tree = bpy.data.node_groups.new("verifier_albedo", "CompositorNodeTree")
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers = tree.nodes.new("CompositorNodeRLayers")
    first = tree.nodes.new("ShaderNodeVectorMath")
    first.operation = "ADD"
    second = tree.nodes.new("ShaderNodeVectorMath")
    second.operation = "ADD"
    alpha = tree.nodes.new("CompositorNodeSetAlpha")
    alpha.inputs["Type"].default_value = "Replace Alpha"
    output = tree.nodes.new("NodeGroupOutput")
    tree.links.new(layers.outputs["Diffuse Color"], first.inputs[0])
    tree.links.new(layers.outputs["Glossy Color"], first.inputs[1])
    tree.links.new(first.outputs["Vector"], second.inputs[0])
    tree.links.new(layers.outputs["Transmission Color"], second.inputs[1])
    tree.links.new(second.outputs["Vector"], alpha.inputs["Image"])
    tree.links.new(layers.outputs["Alpha"], alpha.inputs["Alpha"])
    tree.links.new(alpha.outputs[0], output.inputs[0])
    return tree


def static_factor(socket, groups):
    """Recognize constant mix weights, including user-facing group controls."""
    for _ in range(32):
        if not socket.is_linked:
            return socket.default_value
        upstream = socket.links[0].from_socket
        node = upstream.node
        if node.type == 'VALUE':
            return upstream.default_value
        if node.type == 'REROUTE' and node.inputs[0].is_linked:
            socket = node.inputs[0]
        elif node.type == 'GROUP_INPUT' and groups:
            socket = next(port for port in groups[-1].inputs if port.identifier == upstream.identifier)
            groups = groups[:-1]
        else:
            return None
    return None


def linked_images(surface):
    """Walk live colour paths, matching group sockets by identifier in the calling instance."""
    images, visited = {}, set()

    def walk(socket, groups=(), mapping=None):
        key = (socket, groups, mapping)
        if key in visited:
            return
        visited.add(key)
        if not socket.is_output:
            for link in socket.links:
                if link.is_valid and not link.is_muted:
                    walk(link.from_socket, groups, mapping)
            return
        node = socket.node
        if node.mute:
            for link in node.internal_links:
                if link.to_socket == socket:
                    walk(link.from_socket, groups, mapping)
            return
        if node.type == 'GROUP' and node.node_tree:
            for output in node.node_tree.nodes:
                if output.type == 'GROUP_OUTPUT' and output.is_active_output:
                    for port in output.inputs:
                        if port.identifier == socket.identifier:
                            walk(port, (*groups, node), mapping)
            return
        if node.type == 'GROUP_INPUT' and groups:
            for port in groups[-1].inputs:
                if port.identifier == socket.identifier:
                    walk(port, groups[:-1], mapping)
            return
        if mapping is not None:
            if node.type in ('TEX_COORD', 'UVMAP', 'NEW_GEOMETRY', 'CAMERA', 'ATTRIBUTE'):
                images[mapping].add(f'{node.type}:{socket.name}')
                return
        elif node.type in ('TEX_IMAGE', 'TEX_ENVIRONMENT') and node.image:
            images.setdefault(node.image, set())
            vector = node.inputs['Vector']
            if not vector.is_linked:
                images[node.image].add('implicit UV' if node.type == 'TEX_IMAGE' else 'environment')
            walk(vector, groups, node.image)
            return
        inputs = [port for port in node.inputs if port.enabled]
        if socket.type == 'SHADER' and node.type not in ('MIX_SHADER', 'ADD_SHADER'):
            inputs = [port for port in inputs if port.type == 'SHADER' or
                      port.name in ('Base Color', 'Color', 'Emission Color')]
            strength = node.inputs.get('Emission Strength')
            if strength is not None and not strength.is_linked and strength.default_value == 0:
                inputs = [port for port in inputs if port.name != 'Emission Color']
        if node.type in ('MIX', 'MIX_RGB', 'MIX_SHADER') and len(inputs) == 3:
            factor, first, second = inputs
            weight = static_factor(factor, groups)
            if weight == 0:
                inputs = [first]
            elif weight == 1 and getattr(node, 'blend_type', 'MIX') == 'MIX' and not getattr(node, 'use_alpha', False):
                inputs = [second]
        for port in inputs:
            walk(port, groups, mapping)

    walk(surface)
    return images


def image_grid(image):
    """Block means of actual decoded pixels, including packed and renamed images."""
    width, height = image.size
    if not width or not height or not len(image.pixels):
        return np.zeros((0, 0, 3))
    pixels = np.empty(len(image.pixels), dtype=np.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(height, width, -1)
    pixels = pixels[..., :3] if pixels.shape[-1] >= 3 else pixels[..., :1]
    for axis, size in enumerate((height, width)):
        edges = np.linspace(0, size, 129, dtype=int)
        lengths = np.maximum(np.diff(edges), 1)
        pixels = np.add.reduceat(pixels, edges[:-1], axis=axis)
        pixels /= lengths[:, None, None] if axis == 0 else lengths[None, :, None]
    return np.broadcast_to(pixels, (128, 128, 3)).copy()


def colour_sources(obj):
    images = {}
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    slots = evaluated.material_slots
    for index in {face.material_index for face in evaluated.data.polygons}:
        if index >= len(slots):
            continue
        material = slots[index].material
        if not material or not material.node_tree:
            continue
        output = material.original.node_tree.get_output_node('CYCLES')
        if output:
            for image, mapping in linked_images(output.inputs['Surface']).items():
                images.setdefault(image, set()).update(mapping)
    return images


def principled_base_colour_only() -> int:
    """For the albedo renders: every Principled BSDF (in materials and node groups) sends its whole
    base colour to its diffuse closure: its Metallic, Specular IOR Level, Transmission, Coat, Sheen
    and Subsurface weights are set to 0 (links into them removed). No shader can read these
    inputs, so the colour that reaches each BSDF is the one the main render used, whatever metallic
    or specular settings the agent chose. Returns how many nodes it changed."""
    count = 0
    trees = [m.node_tree for m in bpy.data.materials if m.node_tree] + list(bpy.data.node_groups)
    for tree in trees:
        for node in tree.nodes:
            if node.type != "BSDF_PRINCIPLED":
                continue
            for name in ("Metallic", "Specular IOR Level", "Transmission Weight", "Coat Weight",
                         "Sheen Weight", "Subsurface Weight"):
                socket = node.inputs.get(name)
                if socket is None:
                    continue
                for link in list(socket.links):
                    tree.links.remove(link)
                socket.default_value = 0.0
            count += 1
    return count


def verifier_camera(scene):
    """The verifier's top-down orthographic camera over FRAME (see the module docstring)."""
    camera_data = bpy.data.cameras.new("verifier_camera")
    camera_data.type = "ORTHO"
    camera_data.sensor_fit = "HORIZONTAL"
    camera_data.ortho_scale = PIXEL * FRAME[0]
    camera_data.clip_start = 0.01
    camera_data.clip_end = 100.0
    camera = bpy.data.objects.new("verifier_camera", camera_data)
    camera.location = camera_centre() + (2.0,)
    camera.rotation_euler = (0.0, 0.0, 0.0)
    scene.collection.objects.link(camera)
    scene.camera = camera
    return camera


def camera_centre() -> tuple[float, float]:
    return ((FRAME[0] / 2 - FRAME_OFFSET[0] - REF_W / 2) * PIXEL,
            (FRAME_OFFSET[1] - FRAME[1] / 2 + REF_H / 2) * PIXEL)


def crop_box(vertices: np.ndarray) -> list[int]:
    """[x0, x1, y0, y1]: the pixel rectangle (at ALBEDO_SCALE x FRAME, rows from the top) that holds
    the vertices' projection in the verifier's camera, with ALBEDO_MARGIN frame pixels around."""
    cx, cy = camera_centre()
    px = (vertices[:, 0] - cx) / PIXEL + FRAME[0] / 2
    py = FRAME[1] / 2 - (vertices[:, 1] - cy) / PIXEL
    x0 = max(0, int(math.floor(px.min())) - ALBEDO_MARGIN)
    x1 = min(FRAME[0], int(math.ceil(px.max())) + ALBEDO_MARGIN)
    y0 = max(0, int(math.floor(py.min())) - ALBEDO_MARGIN)
    y1 = min(FRAME[1], int(math.ceil(py.max())) + ALBEDO_MARGIN)
    return [x0 * ALBEDO_SCALE, x1 * ALBEDO_SCALE, y0 * ALBEDO_SCALE, y1 * ALBEDO_SCALE]


def set_crop(render, box: list[int] | None) -> None:
    """Render only `box` (see crop_box) of the frame at ALBEDO_SCALE, or the whole frame."""
    if box is None:
        render.resolution_x, render.resolution_y = FRAME
        render.use_border = False
        render.use_crop_to_border = False
        return
    width, height = FRAME[0] * ALBEDO_SCALE, FRAME[1] * ALBEDO_SCALE
    render.resolution_x, render.resolution_y = width, height
    render.resolution_percentage = 100
    render.use_border = True
    render.use_crop_to_border = True
    x0, x1, y0, y1 = box
    render.border_min_x, render.border_max_x = x0 / width, x1 / width
    render.border_min_y, render.border_max_y = (height - y1) / height, (height - y0) / height


def albedo_settings(scene) -> None:
    """Cycles settings of every albedo render: the colour passes (albedo_tree), read without
    denoising and written as scene-linear floats (OpenEXR), so a colour above 1 is not clipped."""
    cycles = scene.cycles
    cycles.samples = ALBEDO_SAMPLES
    cycles.use_adaptive_sampling = False
    cycles.use_denoising = False
    cycles.seed = 0
    cycles.filter_width = 1.5
    view_layer = bpy.context.view_layer
    view_layer.use_pass_diffuse_color = True
    view_layer.use_pass_glossy_color = True
    view_layer.use_pass_transmission_color = True
    scene.compositing_node_group = albedo_tree()
    scene.render.use_compositing = True
    view = scene.view_settings
    view.view_transform = "Standard"
    view.look = "None"
    view.exposure = 0.0
    view.gamma = 1.0
    view.use_curve_mapping = False
    scene.display_settings.display_device = "sRGB"
    settings = scene.render.image_settings
    if hasattr(settings, "media_type"):
        settings.media_type = "IMAGE"
    settings.file_format = "OPEN_EXR"
    settings.color_mode = "RGBA"
    settings.color_depth = "32"
    settings.exr_codec = "ZIP"


def exr_to_npy(exr: Path, target: Path) -> None:
    """The render's float pixels (rows from the top, RGBA) as a .npy array; the EXR is removed."""
    image = bpy.data.images.load(str(exr), check_existing=False)
    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    np.save(target, pixels.reshape(height, width, 4)[::-1])
    exr.unlink()


class Probe:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.out = Path(args.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.status: dict = {}

    def stage(self, name: str) -> None:
        (self.out / "stage.txt").write_text(name)

    def save_status(self) -> None:
        (self.out / "status.json").write_text(json.dumps(self.status, default=str))

    # ---- load ----

    def load(self) -> bool:
        self.stage("load")
        try:
            bpy.ops.wm.open_mainfile(filepath=self.args.blend, load_ui=False, use_scripts=False)
        except Exception:
            self.status = {"loaded": False, "error": traceback.format_exc(limit=3)[-1500:]}
            self.save_status()
            return False
        removed, left = strip_animation()
        scene = bpy.context.scene
        self.status = {"loaded": True, "scene": scene.name, "scenes": len(bpy.data.scenes),
                       "animation_removed": removed, "animation_left": left,
                       "engine": scene.render.engine,
                       "camera": scene.camera.name if scene.camera else None,
                       "texts": [text.name for text in bpy.data.texts]}
        missing = sorted({str(Path(bpy.path.abspath(image.filepath)))
                          for image in bpy.data.images
                          if image.source == "FILE" and image.packed_file is None and image.filepath
                          and not Path(bpy.path.abspath(image.filepath)).is_file()})
        self.status["missing_images"] = missing[:50]
        self.status["active_camera"] = camera_info(scene)
        self.save_status()
        return True

    # ---- geometry ----

    def renderable_collections(self) -> set[int]:
        found: set[int] = set()

        def walk(layer_collection) -> None:
            collection = layer_collection.collection
            if layer_collection.exclude or collection.hide_render:
                return
            found.add(collection.as_pointer())
            for child in layer_collection.children:
                walk(child)
        walk(bpy.context.view_layer.layer_collection)
        return found

    def renders(self, obj) -> bool:
        """Whether the object takes part in a render of the active view layer."""
        if obj.hide_render or obj.name not in bpy.context.view_layer.objects:
            return False
        return any(c.as_pointer() in self.collections for c in obj.users_collection)

    @staticmethod
    def instance_mesh(obj, matrix) -> tuple[np.ndarray, np.ndarray]:
        mesh = obj.to_mesh()
        if mesh is None:
            return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
        try:
            mesh.calc_loop_triangles()
            count = len(mesh.vertices)
            co = np.empty(count * 3, dtype=np.float64)
            mesh.vertices.foreach_get("co", co)
            tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
            mesh.loop_triangles.foreach_get("vertices", tris)
        finally:
            obj.to_mesh_clear()
        matrix = np.array(matrix, dtype=np.float64)
        co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        return co, tris.reshape(-1, 3)

    def geometry(self) -> None:
        self.stage("geometry")
        scene = bpy.context.scene
        view_layer = bpy.context.view_layer
        # Viewport hiding must not decide what is measured: unhide everything the view layer
        # holds (render visibility and exclusion stay as saved).
        def visit(layer_collection):
            layer_collection.hide_viewport = False
            for child in layer_collection.children:
                visit(child)
        visit(view_layer.layer_collection)
        for collection in bpy.data.collections:
            collection.hide_viewport = False
        for obj in scene.objects:
            obj.hide_viewport = False
            try:
                obj.hide_set(False)
            except RuntimeError:
                pass
        view_layer.update()
        self.collections = self.renderable_collections()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        depsgraph.update()

        # Everything each object brings to the scene: its own evaluated geometry and every
        # instance it generates (geometry nodes, particles, instanced collections), in world space.
        owned: dict[str, list] = {}
        for instance in depsgraph.object_instances:
            source = instance.object
            if source.type not in GEOMETRY_TYPES:
                continue
            owner = instance.parent.original if instance.is_instance and instance.parent else source.original
            try:
                vertices, triangles = self.instance_mesh(source, instance.matrix_world)
            except Exception:
                continue
            if len(vertices):
                owned.setdefault(owner.name, []).append((vertices, triangles))

        def merged(blocks):
            vertices, triangles, offset = [], [], 0
            for v, t in blocks:
                vertices.append(v)
                triangles.append(t + offset)
                offset += len(v)
            return np.concatenate(vertices), np.concatenate(triangles)

        arrays: dict[str, np.ndarray] = {}
        props = {}
        self.prop_vertices: dict[str, np.ndarray] = {}
        for name in PROPS:
            obj = scene.objects.get(name)
            info = {"found": obj is not None, "in_file": name in bpy.data.objects}
            if obj is not None:
                info.update(type=obj.type, renders=self.renders(obj),
                            in_view_layer=obj.name in view_layer.objects,
                            rotation_mode=obj.rotation_mode)
                if obj.type == "MESH" and name in owned:
                    vertices, triangles = merged(owned[name])
                    arrays[f"{name}_vertices"] = vertices
                    arrays[f"{name}_triangles"] = triangles
                    self.prop_vertices[name] = vertices
                    info["vertices"] = int(len(vertices))
                    info["blocks"] = len(owned[name])
            props[name] = info
        self.status["props"] = props

        lo, hi = np.array(TABLE_BOX[0]), np.array(TABLE_BOX[1])
        blocks, table_parts, others = [], [], []
        for obj in view_layer.objects:
            if obj.name in PROPS or obj.name not in owned or not self.renders(obj):
                continue
            vertices, triangles = merged(owned[obj.name])
            box = [vertices.min(axis=0).round(4).tolist(), vertices.max(axis=0).round(4).tolist()]
            if (vertices.min(axis=0) >= lo).all() and (vertices.max(axis=0) <= hi).all():
                table_parts.append({"name": obj.name, "type": obj.type, "vertices": int(len(vertices)),
                                    "box": box})
                blocks.append((vertices, triangles))
            else:
                others.append({"name": obj.name, "type": obj.type, "box": box})
        self.status["table_parts"] = table_parts
        self.status["other_geometry"] = others[:100]
        self.status["lights"] = [
            {"name": obj.name, "type": obj.data.type, "energy": float(getattr(obj.data, "energy", 0.0)),
             "renders": self.renders(obj), "location": [round(v, 4) for v in obj.matrix_world.translation]}
            for obj in view_layer.objects if obj.type == "LIGHT"][:200]
        if blocks:
            table_vertices, table_triangles = merged(blocks)
        else:
            table_vertices, table_triangles = np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
        arrays["table_vertices"] = table_vertices
        arrays["table_triangles"] = table_triangles
        np.savez(self.out / "geometry.npz", **arrays)

        points = np.load(self.args.table_points)
        distances = np.full(len(points), np.inf)
        if len(table_triangles):
            tree = BVHTree.FromPolygons(table_vertices.tolist(), table_triangles.tolist(), all_triangles=True)
            for i, point in enumerate(points):
                found = tree.find_nearest(Vector(point), 0.05)
                if found[0] is not None:
                    distances[i] = found[3]
        np.save(self.out / "table_distance.npy", distances)
        self.table_part_names = [part["name"] for part in table_parts]
        self.status["geometry_done"] = True
        self.save_status()

    # ---- renders ----

    def image_output(self, alpha: bool) -> None:
        settings = bpy.context.scene.render.image_settings
        if hasattr(settings, "media_type"):
            settings.media_type = "IMAGE"
        settings.file_format = "PNG"
        settings.color_mode = "RGBA" if alpha else "RGB"
        settings.color_depth = "8"
        if hasattr(settings, "color_management"):
            settings.color_management = "FOLLOW_SCENE"

    def common_render_settings(self) -> None:
        scene = bpy.context.scene
        render = scene.render
        render.use_compositing = False
        render.use_sequencer = False
        render.use_stamp = False
        render.use_border = False
        render.use_file_extension = True
        render.use_single_layer = True
        render.pixel_aspect_x = render.pixel_aspect_y = 1.0
        if self.args.threads:
            render.threads_mode = "FIXED"
            render.threads = self.args.threads
        bpy.context.view_layer.use = True

    def render(self, path: Path) -> None:
        scene = bpy.context.scene
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        if not path.is_file():
            raise RuntimeError(f"no image written to {path}")

    def gate(self) -> None:
        """The scene as saved, from its own camera, to compare with verification_render.png."""
        self.stage("gate")
        self.status["gate"] = {}
        scene = bpy.context.scene
        if scene.camera is None:
            self.status["gate"] = {"no_camera": True}
            self.save_status()
            return
        self.common_render_settings()
        render = scene.render
        width = render.resolution_x * render.resolution_percentage / 100.0
        height = render.resolution_y * render.resolution_percentage / 100.0
        factor = min(1.0, GATE_MAX_SIDE / max(width, height, 1.0))
        render.resolution_percentage = max(1, int(math.floor(render.resolution_percentage * factor)))
        engine = render.engine
        if engine not in ("CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH"):
            render.engine = "CYCLES"
        if render.engine == "CYCLES":
            scene.cycles.device = "CPU"
            scene.cycles.samples = max(1, min(int(scene.cycles.samples), GATE_MAX_SAMPLES))
            scene.cycles.use_denoising = True
            scene.cycles.time_limit = 0
            bpy.context.view_layer.samples = 0
        elif render.engine.startswith("BLENDER_EEVEE"):
            scene.eevee.taa_render_samples = max(1, min(int(scene.eevee.taa_render_samples),
                                                        GATE_MAX_SAMPLES))
        self.image_output(alpha=True)
        self.status["gate"] = {"engine": engine, "rendered_engine": render.engine,
                               "resolution": [render.resolution_x, render.resolution_y,
                                              render.resolution_percentage],
                               "camera": scene.camera.name}
        self.save_status()
        self.render(self.out / "gate.png")
        self.status["gate"]["done"] = True
        self.save_status()

    def appearance(self) -> None:
        self.stage("appearance-setup")
        scene = bpy.context.scene
        view_layer = bpy.context.view_layer
        sources, grids = {}, {}
        for name in self.prop_vertices:
            sources[name] = []
            for image, mapping in colour_sources(scene.objects[name]).items():
                key = f'image_{len(grids)}'
                grids[key] = image_grid(image)
                sources[name].append({'key': key, 'image': image.name, 'mapping': sorted(mapping)})
        self.status['colour_sources'] = sources
        np.savez(self.out / 'sources.npz', **grids)
        keep = set(PROPS) | set(self.table_part_names)
        hidden = []
        for obj in view_layer.objects:
            if obj.type in ("LIGHT", "CAMERA", "SPEAKER", "LIGHT_PROBE", "LIGHTPROBE"):
                continue
            if obj.name in keep:
                continue
            if not obj.hide_render:
                obj.hide_render = True
                hidden.append(obj.name)
        self.status["hidden_for_appearance"] = hidden[:200]
        for index, name in enumerate(PROPS, start=1):
            obj = scene.objects.get(name)
            if obj is not None:
                obj.pass_index = index
        for name in self.table_part_names:
            scene.objects[name].pass_index = 4

        verifier_camera(scene)

        render = scene.render
        self.common_render_settings()
        render.engine = "CYCLES"
        render.resolution_x, render.resolution_y = FRAME
        render.resolution_percentage = 100
        render.film_transparent = False
        render.use_motion_blur = False
        render.use_simplify = False
        render.use_freestyle = False
        cycles = scene.cycles
        cycles.device = "CPU"
        cycles.samples = REF_SAMPLES
        cycles.use_adaptive_sampling = True
        cycles.adaptive_threshold = 0.01
        cycles.use_denoising = True
        cycles.denoiser = "OPENIMAGEDENOISE"
        cycles.seed = 0
        cycles.use_animated_seed = False
        cycles.time_limit = 0
        cycles.max_bounces = 12
        cycles.diffuse_bounces = 4
        cycles.glossy_bounces = 4
        cycles.transmission_bounces = 12
        cycles.volume_bounces = 0
        cycles.transparent_max_bounces = 8
        cycles.filter_width = 1.5
        cycles.texture_limit_render = "OFF"
        view_layer.samples = 0
        view_layer.use_solid = True
        view_layer.use_strand = True
        self.image_output(alpha=False)

        self.stage("main")
        self.render(self.out / "main.png")

        self.stage("noprops")
        hidden_props = []
        for name in PROPS:
            obj = scene.objects.get(name)
            if obj is not None and not obj.hide_render:
                obj.hide_render = True
                hidden_props.append(obj)
        render.resolution_percentage = 50
        self.render(self.out / "noprops.png")
        render.resolution_percentage = 100
        for obj in hidden_props:
            obj.hide_render = False

        # Everything self-lit: the same view with every light hidden and a black world, so only
        # emission (or a shader that glows for camera rays) still shows.
        self.stage("unlit")
        lit_world = scene.world
        lights_on = [obj for obj in view_layer.objects if obj.type == "LIGHT" and not obj.hide_render]
        for obj in lights_on:
            obj.hide_render = True
        dark = bpy.data.worlds.new("verifier_dark")
        dark.use_nodes = True
        dark.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
        scene.world = dark
        render.resolution_percentage = 25
        cycles.samples = 16
        self.render(self.out / "unlit.png")
        render.resolution_percentage = 100
        cycles.samples = REF_SAMPLES
        scene.world = lit_world
        for obj in lights_on:
            obj.hide_render = False

        # Each prop's surface colour, with the camera, objects, lights and world of main.png.
        self.stage("albedo")
        self.status["principled_normalized"] = principled_base_colour_only()
        saved_view = {key: getattr(scene.view_settings, key)
                      for key in ("view_transform", "look", "exposure", "gamma", "use_curve_mapping")}
        saved_display = scene.display_settings.display_device
        saved_tree = scene.compositing_node_group
        albedo_settings(scene)
        self.crops = {}
        for index, name in enumerate(PROPS, start=1):
            obj = scene.objects.get(name)
            vertices = self.prop_vertices.get(name)
            if obj is None or vertices is None or obj.hide_render:
                continue
            box = crop_box(vertices)
            if box[1] - box[0] < 8 or box[3] - box[2] < 8:
                continue
            set_crop(render, box)
            self.render(self.out / f"albedo_{index}.exr")
            exr_to_npy(self.out / f"albedo_{index}.exr", self.out / f"albedo_{index}.npy")
            self.crops[name] = box
        self.status["albedo_crops"] = self.crops
        set_crop(render, None)
        render.use_compositing = False
        scene.compositing_node_group = saved_tree
        view_layer.use_pass_diffuse_color = False
        view_layer.use_pass_glossy_color = False
        view_layer.use_pass_transmission_color = False
        for key, value in saved_view.items():
            setattr(scene.view_settings, key, value)
        scene.display_settings.display_device = saved_display
        self.image_output(alpha=False)
        cycles.samples = REF_SAMPLES
        cycles.use_adaptive_sampling = True
        cycles.use_denoising = True
        self.save_status()

        self.stage("mask")
        material = bpy.data.materials.new("verifier_mask")
        material.use_nodes = True
        nodes = material.node_tree.nodes
        nodes.clear()
        info = nodes.new("ShaderNodeObjectInfo")
        divide = nodes.new("ShaderNodeMath")
        divide.operation = "DIVIDE"
        divide.inputs[1].default_value = 4.0
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        elements = ramp.color_ramp.elements
        elements[0].position, elements[0].color = 0.0, (0, 0, 0, 1)
        elements[1].position, elements[1].color = 0.2, (1, 0, 0, 1)
        for position, color in ((0.45, (0, 1, 0, 1)), (0.7, (0, 0, 1, 1)), (0.95, (1, 1, 1, 1))):
            element = elements.new(position)
            element.color = color
        emission = nodes.new("ShaderNodeEmission")
        output = nodes.new("ShaderNodeOutputMaterial")
        links = material.node_tree.links
        links.new(info.outputs["Object Index"], divide.inputs[0])
        links.new(divide.outputs[0], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], emission.inputs["Color"])
        links.new(emission.outputs[0], output.inputs["Surface"])
        view_layer.material_override = material
        black = bpy.data.worlds.new("verifier_black")
        scene.world = black
        render.film_transparent = True
        view = scene.view_settings
        view.view_transform = "Standard"
        view.look = "None"
        view.exposure = 0.0
        view.gamma = 1.0
        view.use_curve_mapping = False
        scene.display_settings.display_device = "sRGB"
        cycles.film_exposure = 1.0
        cycles.samples = 1
        cycles.use_adaptive_sampling = False
        cycles.use_denoising = False
        cycles.filter_width = 0.01
        cycles.max_bounces = 0
        for obj in view_layer.objects:
            if obj.type == "LIGHT":
                obj.hide_render = True
        self.image_output(alpha=True)
        self.render(self.out / "mask.png")
        for index, name in enumerate(PROPS, start=1):
            if name in self.crops:
                set_crop(render, self.crops[name])
                self.render(self.out / f"mask_{index}.png")
        set_crop(render, None)
        self.status["appearance_done"] = True
        self.save_status()

    def albedo_reference(self) -> None:
        """The verifier's own albedo crops: each supplied scan, with its supplied texture, at the
        pose fitted to the agent's prop (never the agent's blend)."""
        self.stage("albedo-ref")
        spec = json.loads(Path(self.args.albedo_spec).read_text())
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        objects = {}
        for name, entry in spec["props"].items():
            bpy.ops.wm.obj_import(filepath=entry["mesh"], forward_axis="Y", up_axis="Z")
            obj = bpy.context.selected_objects[0]
            matrix = np.eye(4)
            matrix[:3, :3] = np.array(entry["rotation"])
            matrix[:3, 3] = np.array(entry["origin"])
            obj.matrix_world = Matrix(matrix.tolist())
            objects[name] = obj
        scans = {}
        for name, entry in spec["props"].items():
            path = Path(entry['mesh']).with_name('texture_map.png')
            scans[name] = image_grid(bpy.data.images.load(str(path), check_existing=True))
        np.savez(self.out / 'sources.npz', **scans)
        principled_base_colour_only()
        verifier_camera(scene)
        render = scene.render
        render.engine = "CYCLES"
        self.common_render_settings()
        render.film_transparent = True
        scene.cycles.device = "CPU"
        scene.cycles.max_bounces = 12
        scene.cycles.texture_limit_render = "OFF"
        bpy.context.view_layer.samples = 0
        albedo_settings(scene)
        for name, entry in spec["props"].items():
            for other, obj in objects.items():
                obj.hide_render = other != name
            set_crop(render, entry["crop"])
            exr = self.out / f"ref_albedo_{entry['index']}.exr"
            self.render(exr)
            exr_to_npy(exr, self.out / f"ref_albedo_{entry['index']}.npy")
        self.status = {"loaded": True, "albedo_ref_done": True, "props": sorted(objects)}
        self.save_status()


def main() -> None:
    args = parse_args()
    probe = Probe(args)
    if args.mode == "albedo-ref":
        probe.albedo_reference()
        probe.stage("done")
        return
    if not probe.load():
        return
    if args.mode == "gate":
        probe.gate()
    else:
        probe.geometry()
        probe.appearance()
    probe.stage("done")


if __name__ == '__main__':
    main()
