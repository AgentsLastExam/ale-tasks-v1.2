You are working on a Linux desktop with no network access. Blender 5.0.1 (`blender`) and Godot Engine 4.6.2 (`godot`) are installed and on `PATH`, and also open from the application menu; Python 3.12 (`python`) has NumPy and Pillow.

## Variant
`base`: Atlas Outpost graybox navigation blockout

## Your Task
Finish the Atlas Outpost graybox level-design starter project. This is a level-blockout workflow: author route geometry, re-export the glTF, wire the Godot validation scene, and write the visible handoff metrics.

## Input Files
- Task prompt: `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input/TASK_PROMPT.md`
- Starter project root, which is also the Godot project root (it holds `project.godot`): `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input`
- Blender blockout: `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input/blender/atlas_outpost_blockout.blend`
- Exported glTF starter: `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input/exports/atlas_outpost_blockout.gltf`
- Godot validation scene: `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input/godot/scenes/atlas_outpost_validation.tscn`

## What You Must Do
1. Read `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input/TASK_PROMPT.md` and the visible specs under `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input`.
2. Complete the graybox route layout in the project files.
3. Re-export `exports/atlas_outpost_blockout.gltf` and any referenced sidecar files.
4. Update `godot/scenes/atlas_outpost_validation.tscn` with the required review markers.
5. Fill `docs/layout_handoff.md` with the visible route metrics.
6. Save the completed project under `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output` using the same relative paths as the starter.

## Required Output Paths
- `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output/project.godot`
- `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output/blender/atlas_outpost_blockout.blend`
- `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output/exports/atlas_outpost_blockout.gltf`
- `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output/exports/atlas_outpost_blockout.bin` if referenced by the exported glTF
- `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output/godot/scenes/atlas_outpost_validation.tscn`
- `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output/docs/layout_handoff.md`

## How the Project Is Checked
`TASK_PROMPT.md` states the targets and the rules below in full. In short, every one of these must hold:

- **Objects.** Route anchors are `ANCHOR_<Name>` objects (`<Name>` in letters and digits); the ten starter anchors must remain, and you may move them or add more. Floor tiles are mesh objects named `TILE_<zone>__<AnchorA>__<AnchorB>__<NN>`, cover blocks mesh objects named `COVER_<zone>__<NN>`, line-of-sight blockers mesh objects whose name starts with `BLOCKER_`. Numbering is free, and a Blender duplicate suffix such as `.001` is ignored.
- **Floor cells.** Each `TILE` is one floor cell: its mesh is a slab at most 0.5 m thick, whose outline across that thickness fits a rectangle with both sides 1.5–2.5 m, and which is tilted at most 35° from horizontal (a ramp up to 35° counts). The thickness is the mesh's smallest extent, the outline is the smallest rectangle around the mesh seen along that direction, and the tilt is that direction's angle from vertical.
- **Strips.** All tiles naming the same two anchors (in either order) form one strip, which must run as a chain from one anchor to the other: the first tile's centre 1 m from its anchor, each next tile's centre 2 m from the previous one, the last tile's centre 1 m from the other anchor, each within ±0.1 m, and no two tiles of a strip closer than 1.5 m. A tile's centre is the centre of its mesh's bounding box in world space; an anchor's position is its object origin. A strip's length is 2 m × its tile count.
- **Routes.** A route's length is the sum, over its consecutive anchors, of the shortest path between them through all strips (any strip between any two anchors, added circulation included, counts). `west_infiltration`: EntryWest → RelayConsole → VaultTerminal → ExtractionLift = 48.0 m. `roof_reroute`: RoofInsert → GeneratorSwitch → SecurityCheckpoint → ExtractionLift = 54.0 m. `escort_egress`: BrigGate → MedBayDoor → AtriumCheckpoint → ExtractionLift = 44.0 m.
- **Budgets.** Each zone's tile budget is the tile count of the strip between the two anchors the starter gives that zone: `relay_bay` AtriumCheckpoint–RelayConsole 2, `catwalk` RoofInsert–GeneratorSwitch 7, `service_tunnel` GeneratorSwitch–SecurityCheckpoint 8, `medbay` MedBayDoor–AtriumCheckpoint 6. The zone label in a tile's name is free and does not count toward a budget. Cover blocks are counted by the zone label in their names: `relay_bay` 4, `atrium` 6, `extraction` 3.
- **Sightlines.** An eye point is 1.6 m above an anchor's origin. `sniper_west_to_vault`, from the EntryWest eye point to the VaultTerminal eye point, must pass through a `BLOCKER_` mesh. `roof_to_extract`, from the RoofInsert eye point to the ExtractionLift eye point, must not touch any mesh of the level. Both are tested against the exported glTF's triangles.
- **Blender file.** The `.blend` opens in Blender 5.0.1, and its scene holds the same `TILE_`, `COVER_`, `BLOCKER_` and `ANCHOR_` objects as the glTF, each at the same origin within 0.01 m.
- **Godot scene.** With `output/` as the Godot project root, the scene instances `res://exports/atlas_outpost_blockout.gltf` once, and the glTF imports in Godot 4.6.2 with every `TILE_`, `COVER_` and `BLOCKER_` object as a `MeshInstance3D` and every `ANCHOR_` object as a node. A node named `NavigationRoot` has, below it, a 3D node `<Anchor>Marker` for each of the ten starter anchors (`EntryWestMarker`, `RelayConsoleMarker`, `VaultTerminalMarker`, `ExtractionLiftMarker`, `RoofInsertMarker`, `GeneratorSwitchMarker`, `SecurityCheckpointMarker`, `BrigGateMarker`, `MedBayDoorMarker`, `AtriumCheckpointMarker`), each within 1.0 m of its anchor as the instanced level places it. The check gives Godot only the glTF with its buffer and image files and the project's `.tscn` scenes outside `addons/`, with every script reference removed, and reads the saved scenes without running them: the markers must be saved in the scene or in a scene it instances, and no script runs.
- **Handoff.** In `docs/layout_handoff.md`, each route's section (`## west_infiltration` and so on) has a `route_length_m:` line; the first number after its colon must equal the route's length measured as above.

## Important
- Keep your final deliverables under `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output`.
- Do not modify `/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/input` or any non-output data.
- Export the glTF as a `.gltf` file with its buffer in a `.bin` beside it or embedded, without mesh compression.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
