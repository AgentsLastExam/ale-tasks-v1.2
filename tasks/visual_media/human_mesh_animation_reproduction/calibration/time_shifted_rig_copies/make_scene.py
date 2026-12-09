"""One agent's rig in three copies: every animated armature of the scene (here the rebuilt Task's
gpt-5.6-sol run) is duplicated twice with its meshes, and each copy's action shifted by -3 and +3
frames, so every frame holds the agent's pose at frames f-3, f and f+3 (held at the ends).
usage: blender -b final.blend --python make_scene.py -- out.blend"""
import sys

import bpy

SHIFTS = (-3, 3)
out = sys.argv[sys.argv.index("--") + 1]
scene = bpy.context.scene


def fcurves(action):
    return [c for layer in action.layers for strip in layer.strips
            for bag in strip.channelbags for c in bag.fcurves]


def follows(obj, arm):
    return obj.parent == arm or any(
        m.type == "ARMATURE" and m.object == arm for m in getattr(obj, "modifiers", []))


armatures = [o for o in scene.objects if o.type == "ARMATURE" and o.animation_data
             and o.animation_data.action]
for arm in armatures:
    meshes = [o for o in scene.objects if o.type == "MESH" and follows(o, arm)]
    for shift in SHIFTS:
        copy = arm.copy()
        copy.name = f"{arm.name}_shift{shift:+d}"
        for collection in arm.users_collection:
            collection.objects.link(copy)
        action = arm.animation_data.action.copy()
        for curve in fcurves(action):
            for key in curve.keyframe_points:
                key.co.x += shift
                key.handle_left.x += shift
                key.handle_right.x += shift
            curve.update()
        copy.animation_data.action = action
        if copy.animation_data.action_slot is None:
            copy.animation_data.action_slot = action.slots[0]
        for mesh in meshes:
            twin = mesh.copy()
            twin.name = f"{mesh.name}_shift{shift:+d}"
            for collection in mesh.users_collection:
                collection.objects.link(twin)
            if twin.parent == arm:
                twin.parent = copy
            for modifier in twin.modifiers:
                if modifier.type == "ARMATURE" and modifier.object == arm:
                    modifier.object = copy
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SCENE_OK", sorted(o.name for o in scene.objects))
