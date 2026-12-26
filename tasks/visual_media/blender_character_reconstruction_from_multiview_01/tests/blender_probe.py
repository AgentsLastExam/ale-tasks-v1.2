"""Run by the verifier's Blender 5.0.1 on one deliverable, never on more than one:

    blender -b --factory-startup --disable-autoexec --python blender_probe.py -- \
        --kind obj|glb|blend --input FILE --out-dir DIR
        [--query POINTS.npy --query-distance D]

It loads the file the way the instruction says the evaluator does and writes DIR/geometry.npz
(the world-space vertices and triangles of every mesh the file yields, Blender's +Z-up world)
and DIR/status.json. A file Blender cannot load gives {"loaded": false}; any other failure
leaves no status.json, and DIR/stage.txt names the step that failed (load, extract, query),
so the verifier can tell a file that crashes Blender from its own error.

- obj: Blender's default OBJ importer (forward -Z, up +Y), as v1.1's helper did.
- glb: Blender's default glTF importer, which converts glTF's +Y up to Blender's +Z up.
- blend: opened without running its scripts; every object is unhidden, so geometry the agent
  hid still counts, and each object's evaluated geometry (modifiers, instances, curves and
  text converted to meshes) is taken from the scene's dependency graph.

With --query, DIR/query_distance.npy holds each query point's exact distance to that geometry,
or infinity beyond --query-distance (a BVH tree's nearest-point search).
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=("obj", "glb", "blend"), required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--query")
    parser.add_argument("--query-distance", type=float, default=1.0)
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def clear_scene() -> None:
    # v1.1's helper: the factory startup scene without its objects, its world kept.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablock in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for item in list(datablock):
            if item.users == 0:
                datablock.remove(item)


def unhide_everything() -> None:
    for collection in bpy.data.collections:
        collection.hide_viewport = False
    def visit(layer_collection):
        layer_collection.exclude = False
        layer_collection.hide_viewport = False
        for child in layer_collection.children:
            visit(child)
    for view_layer in bpy.context.scene.view_layers:
        visit(view_layer.layer_collection)
    for obj in bpy.context.scene.objects:
        obj.hide_viewport = False
        try:
            obj.hide_set(False)
        except RuntimeError:
            pass  # not in the active view layer
    bpy.context.view_layer.update()


def world_geometry(only: set[str] | None = None) -> tuple[np.ndarray, np.ndarray, int]:
    """World-space vertices (loose ones too), triangles and object count of the evaluated scene."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    depsgraph.update()
    vertex_blocks, triangle_blocks, offset, objects = [], [], 0, 0
    for instance in depsgraph.object_instances:
        obj = instance.object
        if obj.type not in GEOMETRY_TYPES:
            continue
        if only is not None and obj.original.name not in only:
            continue
        mesh = obj.to_mesh()
        if mesh is None:
            continue
        try:
            mesh.calc_loop_triangles()
            count = len(mesh.vertices)
            if count == 0:
                continue
            co = np.empty(count * 3, dtype=np.float64)
            mesh.vertices.foreach_get("co", co)
            tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
            mesh.loop_triangles.foreach_get("vertices", tris)
        finally:
            obj.to_mesh_clear()
        matrix = np.array(instance.matrix_world, dtype=np.float64)
        co = co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        vertex_blocks.append(co)
        triangle_blocks.append(tris.reshape(-1, 3) + offset)
        offset += count
        objects += 1
    if not vertex_blocks:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), 0
    return np.concatenate(vertex_blocks), np.concatenate(triangle_blocks), objects


def query_distances(vertices: np.ndarray, triangles: np.ndarray, points: np.ndarray, limit: float) -> np.ndarray:
    distances = np.full(len(points), np.inf)
    if len(triangles) == 0:
        return distances
    tree = BVHTree.FromPolygons(vertices.tolist(), triangles.tolist(), all_triangles=True)
    for i, point in enumerate(points):
        found = tree.find_nearest(Vector(point), limit)
        if found[0] is not None:
            distances[i] = found[3]
    return distances


def load(kind: str, path: str) -> set[str] | None:
    """Load the deliverable; the names of the objects it brought, None for a whole blend."""
    if kind == "blend":
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
        unhide_everything()
        return None
    clear_scene()
    before = {obj.name for obj in bpy.data.objects}
    if kind == "obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        bpy.ops.import_scene.gltf(filepath=path)
    return {obj.name for obj in bpy.data.objects if obj.name not in before}


def main() -> None:
    args = parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stage = out / "stage.txt"
    stage.write_text("load")
    try:
        names = load(args.kind, args.input)
    except Exception:  # Blender cannot read the file: the deliverable fails, not the verifier
        (out / "status.json").write_text(json.dumps(
            {"loaded": False, "error": traceback.format_exc(limit=3)[-1500:]}))
        return
    stage.write_text("extract")
    vertices, triangles, objects = world_geometry(names)
    np.savez(out / "geometry.npz", vertices=vertices, triangles=triangles)
    status = {"loaded": True, "objects": objects, "vertices": int(len(vertices)),
              "triangles": int(len(triangles))}
    if args.query:
        stage.write_text("query")
        points = np.load(args.query)
        np.save(out / "query_distance.npy", query_distances(vertices, triangles, points, args.query_distance))
    (out / "status.json").write_text(json.dumps(status))


main()
