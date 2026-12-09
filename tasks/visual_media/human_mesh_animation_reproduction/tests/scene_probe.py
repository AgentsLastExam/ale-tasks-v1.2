"""Read a submitted final.blend inside Blender and write what the scene check needs.

verify.py runs it as an unprivileged user:
  blender --background --factory-startup --disable-autoexec final.blend \
      --python-exit-code 3 --python scene_probe.py -- <out_dir>
Auto-execution is off, so Python drivers and scripts saved in the file do not run.

It steps through frames 1..60 in order, as the OBJ exporter's animation export does (so physics
and other frame-dependent state evolve the same way), and writes:
- <out_dir>/scene.json: frame rate, keyframes, armatures and how much each one's pose changes
  within frames 1..60, the meshes an animated armature deforms, and every geometry object with
  its links to the armatures;
- <out_dir>/frame_XXXX_<mode>.npz for every frame 1..60: the vertices (V) of every geometry
  object of the scene, instances included, as evaluated there, in Blender's world coordinates
  (verify.py chooses the axes the OBJ frames were written in), and their triangles (F, see
  surface_triangles) with the owning object of each (owner). F and owner are written only when
  they differ from the previous frame's of that mode; otherwise F_frame names the frame whose
  file holds them. Objects and collections hidden or excluded in the saved file are shown first:
  hiding the character before saving is not a different scene. <mode> is `viewport`, what the
  OBJ exporter writes with its default Properties: Viewport, and `render`, each modifier as its
  render switch and render subdivision levels say, as Properties: Render writes.
A mesh counts as deformed by an armature when its Armature modifier is enabled for the viewport
or for render as saved (read before the render pass changes the switches), since either export
setting may have produced the frames.
"""

import json
import os
import sys

import bpy
import numpy as np

OUT = sys.argv[sys.argv.index("--") + 1]
FRAMES = range(1, 61)
GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
scene = bpy.context.scene
view_layer = bpy.context.view_layer
objects = list(scene.objects)


def reveal(layer_collection):
    for attribute in ("exclude", "hide_viewport"):
        try:
            setattr(layer_collection, attribute, False)
        except (AttributeError, TypeError, RuntimeError):
            pass
    layer_collection.collection.hide_viewport = False
    for child in layer_collection.children:
        reveal(child)


reveal(view_layer.layer_collection)
for obj in objects:
    obj.hide_viewport = False
    obj.hide_set(False)
objects = list(scene.objects)
armatures = [o for o in objects if o.type == "ARMATURE"]
# Armature modifiers as saved, enabled for the viewport or for render (use_render_settings
# changes the viewport switches later).
armature_modifiers = {
    o.name: [m.object.name for m in o.modifiers
             if m.type == "ARMATURE" and m.object is not None
             and (m.show_viewport or m.show_render)]
    for o in objects if o.type in GEOMETRY_TYPES}


def action_fcurves(action):
    curves = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    if not curves and hasattr(action, "fcurves"):
        curves.extend(action.fcurves)
    return curves


def used_actions(anim):
    actions = []
    if anim is None:
        return actions
    if anim.action is not None:
        actions.append(anim.action)
    for track in anim.nla_tracks:
        if not track.mute:
            actions.extend(s.action for s in track.strips if s.action is not None and not s.mute)
    return actions


def keyframes_of(idblock):
    frames = []
    for action in used_actions(getattr(idblock, "animation_data", None)):
        for curve in action_fcurves(action):
            frames.extend(float(point.co[0]) for point in curve.keyframe_points)
    return frames


def dependencies(obj):
    """Objects this object follows: its parent and its modifiers' and constraints' targets."""
    deps = [obj.parent] if obj.parent is not None else []
    for modifier in obj.modifiers:
        for attribute in ("object", "target"):
            other = getattr(modifier, attribute, None)
            if isinstance(other, bpy.types.Object):
                deps.append(other)
    for constraint in obj.constraints:
        if getattr(constraint, "mute", False):
            continue
        if isinstance(getattr(constraint, "target", None), bpy.types.Object):
            deps.append(constraint.target)
        for target in getattr(constraint, "targets", []):
            if isinstance(getattr(target, "target", None), bpy.types.Object):
                deps.append(target.target)
    return deps


def armature_state(arm):
    rows = [np.array(arm.matrix_world, dtype=np.float64).ravel()]
    rows.extend(np.array(bone.matrix, dtype=np.float64).ravel() for bone in arm.pose.bones)
    return np.concatenate(rows)


def use_render_settings():
    for obj in objects:
        for modifier in getattr(obj, "modifiers", []):
            modifier.show_viewport = modifier.show_render
            if hasattr(modifier, "render_levels") and hasattr(modifier, "levels"):
                modifier.levels = modifier.render_levels


def surface_triangles(mesh):
    """Every way a polygon may reach an OBJ as triangles: Blender's own triangulation, the fan
    from the first corner that readers apply to written polygons, and for quads also the other
    diagonal. A bent quad is not flat, so its two diagonals give surfaces millimetres apart."""
    mesh.calc_loop_triangles()
    blocks = []
    own = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("vertices", own)
    blocks.append(own.reshape(-1, 3))
    count = len(mesh.polygons)
    if count:
        start = np.empty(count, dtype=np.int64)
        total = np.empty(count, dtype=np.int64)
        mesh.polygons.foreach_get("loop_start", start)
        mesh.polygons.foreach_get("loop_total", total)
        corner = np.empty(len(mesh.loops), dtype=np.int64)
        mesh.loops.foreach_get("vertex_index", corner)
        for size in np.unique(total):
            if size < 3:
                continue
            ring = corner[start[total == size][:, None] + np.arange(size)]
            for k in range(1, size - 1):
                blocks.append(ring[:, [0, k, k + 1]])
            if size == 4:
                blocks.append(ring[:, [1, 2, 3]])
                blocks.append(ring[:, [1, 3, 0]])
    return np.concatenate(blocks)


def capture(frame, mode, records, last):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    vertex_blocks, triangle_blocks, owners = [], [], []
    offset = 0
    for instance in depsgraph.object_instances:
        evaluated = instance.object
        if evaluated.type not in GEOMETRY_TYPES:
            continue
        name = evaluated.original.name
        parent = instance.parent.original.name if instance.is_instance and instance.parent else None
        record = records.setdefault(
            name, {"name": name, "type": evaluated.type, "instanced_by": []})
        if parent and parent not in record["instanced_by"]:
            record["instanced_by"].append(parent)
        try:
            mesh = evaluated.to_mesh()
        except RuntimeError:
            continue
        if mesh is None:
            continue
        co = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        tris = surface_triangles(mesh)
        evaluated.to_mesh_clear()
        matrix = np.array(instance.matrix_world, dtype=np.float64)
        world = co @ matrix[:3, :3].T + matrix[:3, 3]
        vertex_blocks.append(world)
        triangle_blocks.append(tris + offset)
        owners.append(np.full(len(tris), list(records).index(name), dtype=np.int32))
        offset += len(co)
    V = np.concatenate(vertex_blocks) if vertex_blocks else np.zeros((0, 3))
    F = np.concatenate(triangle_blocks) if triangle_blocks else np.zeros((0, 3), dtype=np.int64)
    F = F.astype(np.int32)
    owner = np.concatenate(owners) if owners else np.zeros(0, dtype=np.int32)
    path = os.path.join(OUT, f"frame_{frame:04d}_{mode}.npz")
    previous = last.get(mode)
    if previous is not None and np.array_equal(previous[1], F) \
            and np.array_equal(previous[2], owner):
        np.savez(path, V=V, F_frame=previous[0])
    else:
        np.savez(path, V=V, F=F, owner=owner)
        last[mode] = (frame, F, owner)


records = {}
last = {}
states = {a.name: [] for a in armatures}
for mode in ("viewport", "render"):
    if mode == "render":
        use_render_settings()
    for frame in FRAMES:
        scene.frame_set(frame)
        if mode == "viewport":
            for arm in armatures:
                states[arm.name].append(armature_state(arm))
        capture(frame, mode, records, last)

# An armature is animated when its pose or placement changes within frames 1..60: the largest
# difference of any matrix element between two frames.
pose_change = {name: float(np.ptp(np.stack(s), axis=0).max()) if s else 0.0
               for name, s in states.items()}

# Objects that follow an animated armature: the armature, then (to a fixed point) every object
# whose parent, modifier target or constraint target follows it.
driven = {name for name, change in pose_change.items() if change > 1e-4}
changed = True
while changed:
    changed = False
    for obj in objects:
        if obj.name not in driven and any(dep.name in driven for dep in dependencies(obj)):
            driven.add(obj.name)
            changed = True

keyframes = []
for obj in objects:
    keyframes.extend(keyframes_of(obj))
    if obj.type == "MESH" and obj.data.shape_keys is not None:
        keyframes.extend(keyframes_of(obj.data.shape_keys))

for name, record in records.items():
    record["driven"] = name in driven or any(p in driven for p in record["instanced_by"])
deformed = [name for name, targets in armature_modifiers.items()
            if any(target in driven for target in targets)]

info = {
    "blender": bpy.app.version_string,
    "fps": scene.render.fps,
    "fps_base": scene.render.fps_base,
    "frame_start": scene.frame_start,
    "frame_end": scene.frame_end,
    "keyframes_in_1_60": sorted({round(k, 3) for k in keyframes
                                 if 1 - 1e-6 <= k <= 60 + 1e-6})[:200],
    "keyframe_count": len(keyframes),
    "armatures": [{"name": a.name, "bones": len(a.pose.bones), "pose_change": pose_change[a.name]}
                  for a in armatures],
    "armature_deformed": deformed[:50],
    "geometry": list(records.values()),
}
with open(os.path.join(OUT, "scene.json"), "w") as handle:
    json.dump(info, handle)
print("SCENE_PROBE_OK")
