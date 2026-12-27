"""Blender 5.0.1: lay out the Atlas Outpost graybox from a JSON spec, save the .blend, export glTF.

usage: blender -b <starter.blend> --python build_layout.py -- <spec.json> <output dir>

The starter's ANCHOR_ objects are moved (or created) to the spec's anchors and every other
object is replaced. Spec, in Blender axes and metres:
  anchors  {Name: [x, y, z]}
  strips   [{zone, a, b, tiles, via: [[x, y, z], ...] | bend: 1 | -1}]  tiles sit at arc lengths
           end + k * pitch (default 1 and 2 m) along the polyline a -> via -> b; `bend` makes one
           corner on the middle tile, on that side; neither means a straight strip.
           Optional per strip: pitch, end, index_base, indices, name_fmt, allow_length_mismatch,
           tile_scale (default 0.9, 0.9, 0.12: a 1.8 x 1.8 x 0.24 m slab along the strip) and
           roll_deg (a turn of each tile about the strip direction).
  covers   {zone: [[x, y, z], ...]}       0.9 x 0.9 x 1.1 m blocks centred there
  meshes   [{name, loc, dims, rot_z, collection}]   boxes (blockers, walls)
  apply_transforms  true: tiles' transforms are applied into their meshes (origins at 0)
"""

import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

spec_path, outdir = sys.argv[sys.argv.index("--") + 1:][:2]
spec = json.load(open(spec_path))
collections = {c.name: c for c in bpy.data.collections}


def link(obj, name):
    if name not in collections:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
        collections[name] = coll
    collections[name].objects.link(obj)


def box_mesh(name):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bm.to_mesh(me)
    bm.free()
    return me


for obj in list(bpy.data.objects):
    if not obj.name.startswith("ANCHOR_") or obj.name[7:] not in spec["anchors"]:
        bpy.data.objects.remove(obj, do_unlink=True)
anchors = {}
for name, loc in spec["anchors"].items():
    obj = bpy.data.objects.get("ANCHOR_" + name)
    if obj is None:
        obj = bpy.data.objects.new("ANCHOR_" + name, None)
        link(obj, "RouteAnchors")
    obj.location = loc
    anchors[name] = Vector(loc)

TILE = box_mesh("TileMesh")
COVER = box_mesh("CoverMesh")
BOX = box_mesh("BlockerMesh")


def bent(a, b, length, first, sign):
    """One corner P with |a-P| = first and |P-b| = length - first, on side `sign`."""
    d = (b - a).length
    second = length - first
    u = (first * first - second * second + d * d) / (2 * d)
    v = math.sqrt(max(first * first - u * u, 0.0))
    axis = (b - a).normalized()
    side = axis.cross(Vector((0, 0, 1)))
    side = side.normalized() if side.length > 1e-9 else Vector((1, 0, 0))
    return [a, a + axis * u + side * v * sign, b]


def point_at(points, s):
    for p, q in zip(points, points[1:]):
        seg = (q - p).length
        if s <= seg + 1e-9:
            return p + (q - p) * (s / seg), (q - p).normalized()
        s -= seg
    return points[-1], (points[-1] - points[-2]).normalized()


tiles = []
for strip in spec["strips"]:
    a, b = anchors[strip["a"]], anchors[strip["b"]]
    n, pitch, end = strip["tiles"], strip.get("pitch", 2.0), strip.get("end", 1.0)
    length = 2 * end + (n - 1) * pitch
    if "via" in strip:
        points = [a] + [Vector(p) for p in strip["via"]] + [b]
    elif "bend" in strip:
        points = bent(a, b, length, end + ((n - 1) // 2) * pitch, strip["bend"])
    else:
        points = [a, b]
    actual = sum((q - p).length for p, q in zip(points, points[1:]))
    if abs(actual - length) > 1e-4 and not strip.get("allow_length_mismatch"):
        raise SystemExit(f"strip {strip['zone']} {strip['a']}-{strip['b']}: path {actual:.4f} m, "
                         f"tiles need {length:.4f} m")
    numbers = strip.get("indices") or [strip.get("index_base", 1) + k for k in range(n)]
    fmt = strip.get("name_fmt", "TILE_{zone}__{a}__{b}__{n:02d}")
    for k, number in enumerate(numbers):
        pos, direction = point_at(points, end + k * pitch)
        obj = bpy.data.objects.new(fmt.format(zone=strip["zone"], a=strip["a"], b=strip["b"], n=number), TILE)
        obj.location = pos
        obj.rotation_euler = (math.radians(strip.get("roll_deg", 0.0)),
                              -math.asin(max(-1.0, min(1.0, direction.z))),
                              math.atan2(direction.y, direction.x))
        obj.scale = strip.get("tile_scale", (0.9, 0.9, 0.12))
        link(obj, "PlayableLayout")
        tiles.append(obj)

for zone, locations in spec.get("covers", {}).items():
    for i, loc in enumerate(locations, 1):
        obj = bpy.data.objects.new(f"COVER_{zone}__{i:02d}", COVER)
        obj.location = loc
        obj.scale = (0.45, 0.45, 0.55)
        link(obj, "CoverAnchors")

for item in spec.get("meshes", []):
    obj = bpy.data.objects.new(item["name"], BOX)
    obj.location = item["loc"]
    obj.scale = [v / 2 for v in item["dims"]]
    obj.rotation_euler = (0.0, 0.0, item.get("rot_z", 0.0))
    link(obj, item.get("collection", "LOSBlockers"))

if spec.get("apply_transforms"):
    bpy.context.view_layer.update()
    for obj in tiles:
        mesh = obj.data.copy()
        mesh.transform(obj.matrix_world)
        obj.data = mesh
        obj.matrix_world = Matrix.Identity(4)

os.makedirs(os.path.join(outdir, "blender"), exist_ok=True)
os.makedirs(os.path.join(outdir, "exports"), exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(outdir, "blender", "atlas_outpost_blockout.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(outdir, "exports", "atlas_outpost_blockout.gltf"),
                          export_format=spec.get("export_format", "GLTF_SEPARATE"), export_yup=True)
print("BUILD_LAYOUT_DONE", len(tiles), "tiles")
