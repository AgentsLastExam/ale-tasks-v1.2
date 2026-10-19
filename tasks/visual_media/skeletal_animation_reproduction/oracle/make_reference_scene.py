"""Create a diagnostic scene from the release's rigged, animated FBX."""
import sys

import bpy

fbx, output = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.fbx(filepath=fbx, use_anim=True)
if not any(obj.type == 'ARMATURE' for obj in bpy.data.objects):
    raise RuntimeError('Reference FBX has no armature')
if not bpy.data.actions:
    raise RuntimeError('Reference FBX has no animation')
scene = bpy.context.scene
scene.frame_start = int(min(action.frame_range[0] for action in bpy.data.actions))
scene.frame_end = int(max(action.frame_range[1] for action in bpy.data.actions))
bpy.ops.wm.save_as_mainfile(filepath=output)
