"""The reference motion on a rig Rigify generates. The metarig is the reference rig's own bones
(MPFB's default rig) at rest: each finger a limbs.super_finger chain, whose bend mechanism runs on
scripted expression drivers ((1-sy)*pi) and whose deform bones follow by constraints, and every
other bone basic.super_copy (a control, an ORG bone and a DEF bone following it by Copy
Transforms constraints). Rigify generates the rig; the meshes' vertex groups move to the DEF
bones and their Armature modifiers to the generated rig; the reference action drives the
controls, which keep the metarig bones' names; the reference rig is deleted, the metarig kept.
usage: blender -b reference_30fps.blend --python make_scene.py -- out.blend"""
import sys

import addon_utils
import bpy

out = sys.argv[sys.argv.index("--") + 1]
addon_utils.enable("rigify", default_set=True)
scene = bpy.context.scene
ref = bpy.data.objects["Human.rig"]
action = ref.animation_data.action
RENAME = {"root": "hips"}  # Rigify adds a bone named root of its own
FINGERS = [f"finger{n}-{{}}.{side}" for n in range(1, 6) for side in "LR"]

meta = ref.copy()
meta.data = ref.data.copy()
meta.name = meta.data.name = "metarig"
meta.animation_data_clear()
scene.collection.objects.link(meta)
for old, new in RENAME.items():
    meta.data.bones[old].name = new
for bone in meta.pose.bones:
    bone.location = (0, 0, 0)
    bone.rotation_euler = (0, 0, 0)
    bone.rotation_quaternion = (1, 0, 0, 0)
    bone.scale = (1, 1, 1)

for obj in scene.objects:
    obj.select_set(False)
bpy.context.view_layer.objects.active = meta
meta.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
gaps = []
for finger in FINGERS:
    for k in (2, 3):
        child = meta.data.edit_bones[finger.format(k)]
        gaps.append((child.head - meta.data.edit_bones[finger.format(k - 1)].tail).length)
        child.use_connect = True  # Rigify chains follow connected bones
print("FINGER_JOINT_GAP_MAX", max(gaps))
bpy.ops.object.mode_set(mode="POSE")
# Rigify lays its controls out by the metarig's bone collections and their UI rows.
if not meta.data.collections_all:
    meta.data.collections.new("Body")
for row, collection in enumerate(meta.data.collections_all, start=1):
    collection.rigify_ui_row = row
for bone in meta.data.bones:
    if not bone.collections:
        meta.data.collections_all[0].assign(bone)
chain_heads = {finger.format(1) for finger in FINGERS}
chain_rest = {finger.format(k) for finger in FINGERS for k in (2, 3)}
for bone in meta.pose.bones:
    if bone.name in chain_heads:
        bone.rigify_type = "limbs.super_finger"
        bone.rigify_parameters.bbones = 1
        bone.rigify_parameters.make_extra_ik_control = False
    elif bone.name not in chain_rest:
        bone.rigify_type = "basic.super_copy"
        bone.rigify_parameters.make_control = True
        bone.rigify_parameters.make_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.pose.rigify_generate()
rig = meta.data.rigify_target_rig
print("GENERATED", rig.name, len(rig.data.bones), "bones")

for curve in [c for layer in action.layers for strip in layer.strips
              for bag in strip.channelbags for c in bag.fcurves]:
    for old, new in RENAME.items():
        curve.data_path = curve.data_path.replace(f'pose.bones["{old}"]', f'pose.bones["{new}"]')
ref.animation_data.action = None
rig.animation_data_create()
rig.animation_data.action = action
if rig.animation_data.action_slot is None:
    rig.animation_data.action_slot = action.slots[0]
metarig_names = {b.name for b in meta.data.bones}
for bone in rig.pose.bones:
    if bone.name in metarig_names:
        bone.rotation_mode = "XYZ"  # the reference action keys Euler XYZ

deform = {b.name for b in rig.data.bones if b.use_deform}
moved = 0
for obj in scene.objects:
    if obj.type != "MESH":
        continue
    for modifier in obj.modifiers:
        if modifier.type == "ARMATURE" and modifier.object == ref:
            modifier.object = rig
    if obj.parent == ref:
        obj.parent = rig  # both rigs sit at the identity, so the parent inverse stays valid
    for group in obj.vertex_groups:
        name = "DEF-" + RENAME.get(group.name, group.name)
        if name in deform:
            group.name = name
            moved += 1
print("VERTEX_GROUPS_TO_DEF", moved)
bpy.data.objects.remove(ref)
drivers = [d for d in rig.animation_data.drivers]
scripted = [d.driver.expression for d in drivers if d.driver.type == "SCRIPTED"]
print("DRIVERS", len(drivers), "scripted", len(scripted), sorted(set(scripted))[:10],
      "constraints", sum(len(b.constraints) for b in rig.pose.bones))
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=out)
print("SCENE_OK")
