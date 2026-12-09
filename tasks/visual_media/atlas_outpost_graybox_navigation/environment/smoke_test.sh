#!/usr/bin/env bash
# Build-time smoke test, run as the agent: fails the image build when Blender or Godot cannot do
# the Task's basic steps offline. usage: smoke_test.sh <task input dir>
set -euo pipefail
input=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME=$work/home
mkdir -p "$HOME"
blender --version | head -1 | grep -qx 'Blender 5.0.1'
godot --headless --version | grep -q '^4\.6\.2\.stable'
blender -b --factory-startup "$input/blender/atlas_outpost_blockout.blend" --python-expr "
import bpy
names = [o.name for o in bpy.context.scene.objects]
assert len(names) == 51, len(names)
assert all(o.dimensions.z < 0.3 for o in bpy.data.objects if o.name.startswith('TILE_'))
bpy.ops.export_scene.gltf(filepath='$work/smoke.gltf', export_format='GLTF_SEPARATE')
print('SMOKE_BLENDER_OK')
" | grep -q SMOKE_BLENDER_OK
test -s "$work/smoke.gltf" && test -s "$work/smoke.bin"
cp -r "$input" "$work/project"
cat > "$work/project/smoke.gd" <<'GD'
extends SceneTree
func _initialize() -> void:
	var scene: PackedScene = load("res://godot/scenes/atlas_outpost_validation.tscn")
	var root := scene.instantiate()
	var level := root.get_node("LevelImport")
	var anchors := 0
	for child in level.find_children("ANCHOR_*", "", true, false):
		anchors += 1
	print("SMOKE_GODOT anchors=%d markers=%d" % [anchors, root.get_node("NavigationRoot").get_child_count()])
	root.free()
	quit(0)
GD
godot --headless --path "$work/project" --import > "$work/import.log" 2>&1
godot --headless --path "$work/project" --script res://smoke.gd > "$work/run.log" 2>&1
grep -q 'SMOKE_GODOT anchors=10 markers=6' "$work/run.log" || { cat "$work/import.log" "$work/run.log"; exit 1; }
echo "smoke test passed"
