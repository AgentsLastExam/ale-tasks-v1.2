"""Bring the release reference scene's material and lighting values into its rubric."""
import json
import sys
from pathlib import Path

import bpy

spec = json.loads(Path(sys.argv[sys.argv.index('--') + 1]).read_text(encoding='utf-8'))
for expected in spec['objects']:
    obj = bpy.data.objects[expected['name']]
    material = obj.active_material
    principled = next(node for node in material.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
    principled.inputs['Base Color'].default_value = (*expected['material']['base_color_rgb'], 1.0)
    principled.inputs['Roughness'].default_value = expected['material']['roughness']
    principled.inputs['Metallic'].default_value = expected['material']['metallic']

for name in ('key_light', 'fill_light', 'rim_light'):
    light = bpy.data.objects[name]
    light.location = spec['lighting'][name]['position']
    light.data.energy = spec['lighting'][name]['energy']

bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
