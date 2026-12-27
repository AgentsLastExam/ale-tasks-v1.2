extends SceneTree
# Godot 4.6.2, run headless in the delivered project after `--import`: completes the validation
# scene's review markers. Each <Anchor>Marker under NavigationRoot (added when missing) is placed
# on its anchor as the instanced glTF positions it, and the scene is saved through Godot itself.

const SCENE := "res://godot/scenes/atlas_outpost_validation.tscn"
const ANCHORS := ["EntryWest", "RelayConsole", "VaultTerminal", "ExtractionLift", "RoofInsert",
	"GeneratorSwitch", "SecurityCheckpoint", "BrigGate", "MedBayDoor", "AtriumCheckpoint"]


func _global(node: Node) -> Transform3D:
	var t := Transform3D.IDENTITY
	var cur: Node = node
	while cur is Node3D:
		t = (cur as Node3D).transform * t
		cur = cur.get_parent()
	return t


func _initialize() -> void:
	var root: Node3D = (load(SCENE) as PackedScene).instantiate()
	var level: Node = root.get_node("LevelImport")
	var nav: Node3D = root.get_node("NavigationRoot")
	var nav_inverse := _global(nav).affine_inverse()
	for a in ANCHORS:
		var anchor: Node3D = level.find_children("ANCHOR_" + a, "", true, false)[0]
		var marker: Node3D = nav.get_node_or_null(a + "Marker")
		if marker == null:
			marker = Marker3D.new()
			marker.name = a + "Marker"
			nav.add_child(marker)
			marker.owner = root
		marker.transform = Transform3D(Basis.IDENTITY, (nav_inverse * _global(anchor)).origin)
	var packed := PackedScene.new()
	var err := packed.pack(root)
	if err == OK:
		err = ResourceSaver.save(packed, SCENE)
	print("PLACE_MARKERS ", "OK" if err == OK else "FAILED %d" % err)
	root.free()
	quit(0 if err == OK else 1)
