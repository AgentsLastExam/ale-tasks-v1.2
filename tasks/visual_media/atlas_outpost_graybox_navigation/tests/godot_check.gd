extends SceneTree
# Reads the delivered validation scene in Godot 4.6.2 headless, after a fresh `--import` of the
# sanitized project verify.py builds (the glTF with its files and the .tscn scenes, every script
# reference removed), and writes what it finds as JSON to $ATLAS_GODOT_RESULT; verify.py decides.
#
# No scene of the agent is instantiated: its SceneState, and recursively that of every scene it
# instances, is replayed into plain Node3D/Node copies carrying only the spatial properties, each
# recorded with the class its scene gives it (an instanced scene's root class from its own
# SceneState). Only the instanced glTF (the importer's own scene) is instantiated, to read its
# anchors and the names of its meshes and nodes.

const SCENE := "res://godot/scenes/atlas_outpost_validation.tscn"
const LEVEL := "res://exports/atlas_outpost_blockout.gltf"
const ANCHORS := ["EntryWest", "RelayConsole", "VaultTerminal", "ExtractionLift", "RoofInsert",
	"GeneratorSwitch", "SecurityCheckpoint", "BrigGate", "MedBayDoor", "AtriumCheckpoint"]
const SPATIAL := ["transform", "basis", "position", "rotation_edit_mode", "rotation_order",
	"rotation", "rotation_degrees", "quaternion", "scale", "top_level"]
const MAX_DEPTH := 8

var by_path := {}  # scene-relative path -> mirror node
var types := {}  # path -> class name the scene gives the node
var instances := []
var levels := []  # paths of nodes instancing LEVEL


func _vec(v: Vector3) -> Array:
	return [v.x, v.y, v.z]


func _global_position(node: Node) -> Vector3:
	# Godot's own rule, without entering the tree: a Node3D's transform composes with its
	# Node3D ancestors' up to the first top_level one or the first non-3D parent.
	var t := Transform3D.IDENTITY
	var cur: Node = node
	while cur is Node3D:
		t = (cur as Node3D).transform * t
		if (cur as Node3D).top_level:
			break
		cur = cur.get_parent()
	return t.origin


func _join(prefix: String, rel: String) -> String:
	if rel == "." or rel == "":
		return prefix
	if prefix == ".":
		return rel
	return prefix + "/" + rel


func _finish(result: Dictionary) -> void:
	var f := FileAccess.open(OS.get_environment("ATLAS_GODOT_RESULT"), FileAccess.WRITE)
	f.store_string(JSON.stringify(result))
	f.close()
	quit(0)


func _replay(state: SceneState, prefix: String, depth: int) -> Node:
	# Mirrors the scene of `state` with its root at path `prefix` and returns the root's mirror.
	for i in state.get_node_count():
		var path := _join(prefix, str(state.get_node_path(i)))
		var parent_rel := str(state.get_node_path(i, true))
		var node: Node = null
		var fresh := true
		var sub: PackedScene = state.get_node_instance(i)
		if sub != null:
			instances.append({"path": path, "scene": sub.resource_path})
			if sub.resource_path == LEVEL:
				levels.append(path)
				node = sub.instantiate()
				types[path] = node.get_class()
			elif depth < MAX_DEPTH and sub.get_state().get_node_count() > 0:
				node = _replay(sub.get_state(), path, depth + 1)  # sets types[path]
			else:
				node = Node.new()
				types[path] = ""
		elif by_path.has(path):
			node = by_path[path]  # a node inside an instance, with overridden properties
			fresh = false
		else:
			var type := state.get_node_type(i)
			types[path] = type
			if type != "" and ClassDB.is_parent_class(type, "Node3D"):
				node = Node3D.new()
			else:
				node = Node.new()
		if fresh:
			node.name = state.get_node_name(i)
			if i > 0 and parent_rel != "":
				var parent_path := _join(prefix, parent_rel)
				if by_path.has(parent_path):
					by_path[parent_path].add_child(node)
				elif by_path.has(prefix):
					by_path[prefix].add_child(node)  # orphan path: keep it but outside NavigationRoot
			by_path[path] = node
			if sub != null and sub.resource_path == LEVEL:
				for child in node.find_children("*", "", true, false):
					by_path[path + "/" + str(node.get_path_to(child))] = child
		if node is Node3D:
			for j in state.get_node_property_count(i):
				var prop := state.get_node_property_name(i, j)
				if prop in SPATIAL:
					node.set(prop, state.get_node_property_value(i, j))
	return by_path.get(prefix)


func _initialize() -> void:
	var result := {"godot": Engine.get_version_info()["string"]}
	ResourceLoader.set_abort_on_missing_resources(false)
	var level_res = ResourceLoader.load(LEVEL, "", ResourceLoader.CACHE_MODE_REUSE)
	result["level_loads"] = level_res is PackedScene
	var packed = ResourceLoader.load(SCENE, "", ResourceLoader.CACHE_MODE_REUSE)
	result["scene_loads"] = packed is PackedScene
	if not (packed is PackedScene):
		_finish(result)
		return
	_replay(packed.get_state(), ".", 0)
	result["instances"] = instances
	result["level_instances"] = levels

	var anchors := {}
	var level_meshes := []
	var level_nodes := []
	if levels.size() >= 1:
		var level: Node = by_path[levels[0]]
		for child in level.find_children("*", "", true, false):
			level_nodes.append(str(child.name))
			if child is MeshInstance3D:
				level_meshes.append(str(child.name))
		for a in ANCHORS:
			var hit := level.find_children("ANCHOR_" + a, "", true, false)
			if hit.size() > 0 and hit[0] is Node3D:
				anchors[a] = _vec(_global_position(hit[0]))
	result["level_meshes"] = level_meshes
	result["level_nodes"] = level_nodes
	result["anchors"] = anchors

	var nav_paths := []
	for path in by_path.keys():
		if types.has(path) and str(by_path[path].name) == "NavigationRoot":
			nav_paths.append(path)
	result["navigation_roots"] = nav_paths
	var markers := {}
	for a in ANCHORS:
		var name: String = a + "Marker"
		var entry := {"found": false}
		for path in by_path.keys():
			if not types.has(path) or str(by_path[path].name) != name:
				continue
			var type: String = types[path]
			entry = {"found": true, "path": path, "type": type,
				"is_3d": by_path[path] is Node3D and type != "" and ClassDB.is_parent_class(type, "Node3D"),
				"under_navigation_root": false}
			for nav in nav_paths:
				if nav == "." or str(path).begins_with(str(nav) + "/"):
					entry["under_navigation_root"] = true
			if by_path[path] is Node3D:
				entry["global"] = _vec(_global_position(by_path[path]))
			if entry["under_navigation_root"]:
				break
		markers[a] = entry
	result["markers"] = markers
	_finish(result)
