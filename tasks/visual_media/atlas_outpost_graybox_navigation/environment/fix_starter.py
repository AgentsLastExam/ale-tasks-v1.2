"""Blender 5.0.1 script, run once at image build on v1.1's starter .blend.

v1.1's 39 starter tiles were upright 1.8 x 0.24 x 1.8 m slabs (scale 0.9, 0.12, 0.9): walls, not
floor tiles. This lays each one flat in place (1.8 x 1.8 x 0.24 m, centred where it was), saves
the .blend and re-exports the starter glTF from it, so both starter files show the same layout.
usage: blender -b <starter.blend> --python fix_starter.py -- <task input dir>
"""

import os
import sys

import bpy

input_dir = sys.argv[sys.argv.index("--") + 1]
tiles = [o for o in bpy.data.objects if o.name.startswith("TILE_")]
assert len(tiles) == 39, len(tiles)
for tile in tiles:
    assert tuple(round(v, 3) for v in tile.scale) == (0.9, 0.12, 0.9), (tile.name, tile.scale)
    tile.scale = (0.9, 0.9, 0.12)
bpy.context.preferences.filepaths.save_version = 0  # no .blend1 backup
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
bpy.ops.export_scene.gltf(
    filepath=os.path.join(input_dir, "exports", "atlas_outpost_blockout.gltf"),
    export_format="GLTF_SEPARATE",
    export_yup=True,
)
