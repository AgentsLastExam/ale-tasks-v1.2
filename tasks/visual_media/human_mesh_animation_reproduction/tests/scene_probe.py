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
The probe also records the unsubdivided rest surface, polygon boundaries, and counterfactual
poses with the keyed, moving rigs' modifiers disabled in the same evaluation mode.
"""

import json
import math
import os
import sys

import numpy as np

FRAMES = range(1, 61)
GEOMETRY_TYPES = {"MESH", "CURVE", "SURFACE", "FONT", "META"}


def reveal(layer_collection):
    for attribute in ("exclude", "hide_viewport"):
        try:
            setattr(layer_collection, attribute, False)
        except (AttributeError, TypeError, RuntimeError):
            pass
    layer_collection.collection.hide_viewport = False
    for child in layer_collection.children:
        reveal(child)


def action_times(binding):
    if not binding.action or not binding.action_slot:
        return set()
    return {float(point.co[0]) for layer in binding.action.layers for strip in layer.strips
            for bag in strip.channelbags if bag.slot_handle == binding.action_slot.handle
            for curve in bag.fcurves if not curve.mute and not getattr(curve.group, 'mute', False)
            for point in curve.keyframe_points}


def strip_times(strip):
    if strip.mute or strip.frame_start > 60 or strip.frame_end < 1:
        return
    if strip.type == 'META':
        for child in strip.strips:
            yield from strip_times(child)
        return
    times = action_times(strip)
    if not times:
        return
    if strip.use_animated_time:
        for curve in strip.fcurves:
            if curve.data_path == 'strip_time' and not curve.mute:
                for point in curve.keyframe_points:
                    if strip.frame_start <= point.co[0] <= strip.frame_end:
                        yield point.co[0]
        return
    start, end = strip.action_frame_start, strip.action_frame_end
    period = (end - start) * strip.scale
    for key in times:
        if start <= key <= end:
            offset = end - key if strip.use_reverse else key - start
            first = strip.frame_start + offset * strip.scale
            for repeat in range(math.ceil(strip.repeat)):
                mapped = first + repeat * period
                if mapped <= strip.frame_end + 1e-6:
                    yield mapped


def keyframes_of(idblock):
    anim = getattr(idblock, 'animation_data', None)
    if not anim:
        return set()
    tracks = [track for track in anim.nla_tracks if anim.use_nla and not track.mute]
    solo = [track for track in tracks if track.is_solo]
    times = set() if solo else action_times(anim)
    for track in solo or tracks:
        for strip in track.strips:
            times.update(strip_times(strip))
    return {round(time, 5) for time in times if 1 - 1e-6 <= time <= 60 + 1e-6}


def dependencies(obj):
    """Objects this object follows: its parent and its modifiers' and constraints' targets."""
    deps = [obj.parent] if obj.parent is not None else []
    for modifier in obj.modifiers:
        for attribute in ("object", "target"):
            other = getattr(modifier, attribute, None)
            if isinstance(other, bpy.types.Object):
                deps.append(other)
    constraints = list(obj.constraints)
    if obj.type == 'ARMATURE':
        constraints.extend(constraint for bone in obj.pose.bones for constraint in bone.constraints)
    for constraint in constraints:
        if getattr(constraint, "mute", False):
            continue
        if isinstance(getattr(constraint, "target", None), bpy.types.Object):
            deps.append(constraint.target)
        if isinstance(getattr(constraint, "pole_target", None), bpy.types.Object):
            deps.append(constraint.pole_target)
        for target in getattr(constraint, "targets", []):
            if isinstance(getattr(target, "target", None), bpy.types.Object):
                deps.append(target.target)
    return deps


def control_keys(arm):
    pending, seen, times = [arm, arm.data], set(), set()
    while pending:
        block = pending.pop()
        if block in seen:
            continue
        seen.add(block)
        times.update(keyframes_of(block))
        if isinstance(block, bpy.types.Object):
            pending.extend(dependencies(block))
            if block.data is not None:
                pending.append(block.data)
        anim = getattr(block, 'animation_data', None)
        if anim:
            pending.extend(target.id for curve in anim.drivers if not curve.mute
                           for variable in curve.driver.variables for target in variable.targets
                           if target.id is not None)
    return times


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
    rings = []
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
            if size == 4:
                rings.append(ring)
            for k in range(1, size - 1):
                blocks.append(ring[:, [0, k, k + 1]])
                if size != 4:
                    rings.append(ring[:, [0, k, k + 1, k + 1]])
            if size == 4:
                blocks.append(ring[:, [1, 2, 3]])
                blocks.append(ring[:, [1, 3, 0]])
    return np.concatenate(blocks), np.concatenate(rings) if rings else np.empty((0, 4), int)


def capture(frame, mode, records, last):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    vertex_blocks, triangle_blocks, owners, polygons, vertex_owners = [], [], [], [], []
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
        tris, rings = surface_triangles(mesh)
        evaluated.to_mesh_clear()
        matrix = np.array(instance.matrix_world, dtype=np.float64)
        world = co @ matrix[:3, :3].T + matrix[:3, 3]
        vertex_blocks.append(world)
        triangle_blocks.append(tris + offset)
        polygons.append(rings + offset)
        vertex_owners.append(np.full(len(world), list(records).index(name), dtype=np.int32))
        owners.append(np.full(len(tris), list(records).index(name), dtype=np.int32))
        offset += len(co)
    V = np.concatenate(vertex_blocks) if vertex_blocks else np.zeros((0, 3))
    F = np.concatenate(triangle_blocks) if triangle_blocks else np.zeros((0, 3), dtype=np.int64)
    F = F.astype(np.int32)
    owner = np.concatenate(owners) if owners else np.zeros(0, dtype=np.int32)
    topology = dict(F=F, owner=owner,
                    rings=np.concatenate(polygons).astype(np.int32) if polygons else np.empty((0, 4), int),
                    objects=np.concatenate(vertex_owners) if vertex_owners else np.empty(0, int))
    path = os.path.join(OUT, f"frame_{frame:04d}_{mode}.npz")
    previous = last.get(mode)
    if previous is not None and all(np.array_equal(previous[1][key], value)
                                    for key, value in topology.items()):
        np.savez(path, V=V, F_frame=previous[0])
    else:
        np.savez(path, V=V, **topology)
        last[mode] = (frame, topology)


def rest_surface(mode, records):
    scene.frame_set(1)
    poses = {arm.data: arm.data.pose_position for arm in armatures}
    subdivisions = {}
    muted = []
    disabled = []
    for obj in objects:
        for mod in obj.modifiers:
            if not mod.show_viewport:
                continue
            if mod.type == 'SUBSURF' and mod.levels:
                subdivisions[obj.name] = subdivisions.get(obj.name, 0) + mod.levels
            elif mod.type != 'TRIANGULATE':
                continue
            disabled.append(mod)
            mod.show_viewport = False
        if obj.type == 'MESH' and obj.data.shape_keys:
            for key in list(obj.data.shape_keys.key_blocks)[1:]:
                if not key.mute:
                    muted.append(key)
                    key.mute = True
    for rig in poses:
        rig.pose_position = 'REST'
    view_layer.update()
    capture(1, mode + '_base', records, {})
    for rig, position in poses.items():
        rig.pose_position = position
    for key in muted:
        key.mute = False
    for mod in disabled:
        mod.show_viewport = True
    return subdivisions


def measure_mode(mode, records, keys):
    states = {arm.name: [] for arm in armatures}
    last = {}
    for frame in FRAMES:
        scene.frame_set(frame)
        for arm in armatures:
            states[arm.name].append(armature_state(arm))
        capture(frame, mode, records, last)
    changes = {name: float(np.ptp(values, axis=0).max()) for name, values in states.items()}
    moving = {name for name in changes if changes[name] > 1e-4 and keys[name]}
    samples = {1, 15, 30, 45, 60}
    for name in moving:
        excursion = np.linalg.norm(np.array(states[name]) - states[name][0], axis=1)
        samples.add(int(np.argmax(excursion)) + 1)
    bound = set()
    for frame in sorted(samples):
        scene.frame_set(frame)
        disabled = []
        for obj in objects:
            for mod in obj.modifiers:
                if (mod.type == 'ARMATURE' and mod.show_viewport and mod.object
                        and mod.object.name in moving):
                    bound.add(obj.name)
                    disabled.append(mod)
                    mod.show_viewport = False
        view_layer.update()
        capture(frame, mode + '_off', records, last)
        for mod in disabled:
            mod.show_viewport = True
    driven = set(moving)
    while True:
        followers = {obj.name for obj in objects if any(dep.name in driven for dep in dependencies(obj))}
        if followers <= driven:
            break
        driven.update(followers)
    return dict(changes=changes, samples=sorted(samples), bound=sorted(bound), driven=sorted(driven),
                subdivisions=rest_surface(mode, records))


def probe():
    reveal(view_layer.layer_collection)
    for obj in objects:
        obj.hide_viewport = False
        obj.hide_set(False)
    keys = {arm.name: control_keys(arm) for arm in armatures}
    records = {}
    modes = {'viewport': measure_mode('viewport', records, keys)}
    use_render_settings()
    modes['render'] = measure_mode('render', records, keys)
    for name, record in records.items():
        record['driven'] = any(name in info['driven'] or set(record['instanced_by']).intersection(info['driven'])
                               for info in modes.values())
    times = set().union(*keys.values())
    return {
        'blender': bpy.app.version_string,
        'fps': scene.render.fps, 'fps_base': scene.render.fps_base,
        'frame_start': scene.frame_start, 'frame_end': scene.frame_end,
        'linked_libraries': sum(library.packed_file is None for library in bpy.data.libraries),
        'keyframes_in_1_60': sorted(times)[:200], 'keyframe_count': len(times),
        'armatures': [dict(name=arm.name, bones=len(arm.pose.bones), control_keys=len(keys[arm.name]),
                           pose_change=max(info['changes'][arm.name] for info in modes.values()))
                      for arm in armatures],
        'armature_bound': sorted(set().union(*(info['bound'] for info in modes.values()))),
        'geometry': list(records.values()), 'modes': modes,
    }


if __name__ == '__main__':
    import bpy

    OUT = sys.argv[sys.argv.index('--') + 1]
    scene = bpy.context.scene
    view_layer = bpy.context.view_layer
    objects = list(scene.objects)
    armatures = [obj for obj in objects if obj.type == 'ARMATURE']
    with open(os.path.join(OUT, 'scene.json'), 'w') as handle:
        json.dump(probe(), handle)
    print('SCENE_PROBE_OK')
