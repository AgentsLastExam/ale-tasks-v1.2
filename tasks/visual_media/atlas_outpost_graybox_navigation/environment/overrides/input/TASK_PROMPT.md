# Task: Build a Multi-Route Graybox Level for Blender + Godot

Use `Blender 5.0.1` and `Godot Engine 4.6.2` on this Linux machine to finish the
`Atlas Outpost` level-blockout starter project. This task is a level-design
grayboxing workflow, not a gameplay-scripting task.

You must deliver all of the following, at these paths below the project root:

- `project.godot` (the project root is also the Godot project root)
- `blender/atlas_outpost_blockout.blend`
- `exports/atlas_outpost_blockout.gltf` and any referenced sidecar files
- `godot/scenes/atlas_outpost_validation.tscn`
- `docs/layout_handoff.md`

## Goal

Turn the starter into a reviewable infiltration-outpost graybox that supports
the visible route briefs and robust supporting circulation through the outpost.
The exported layout is judged from the geometry in the authored glTF, not from
any submission-owned summary file. The starter's strips are incomplete: they do
not yet meet the targets or the strip rules below.

## Visible route targets

- `west_infiltration`: EntryWest → RelayConsole → VaultTerminal → ExtractionLift, `48.0 m`
- `roof_reroute`: RoofInsert → GeneratorSwitch → SecurityCheckpoint → ExtractionLift, `54.0 m`
- `escort_egress`: BrigGate → MedBayDoor → AtriumCheckpoint → ExtractionLift, `44.0 m`

## Required zone budgets

Each zone's tiles are the strip between the two anchors the starter gives it:

- `relay_bay` (AtriumCheckpoint – RelayConsole): `2` tiles
- `catwalk` (RoofInsert – GeneratorSwitch): `7` tiles
- `service_tunnel` (GeneratorSwitch – SecurityCheckpoint): `8` tiles
- `medbay` (MedBayDoor – AtriumCheckpoint): `6` tiles

## Required cover and LOS facts

- `relay_bay` cover blocks: `4`
- `atrium` cover blocks: `6`
- `extraction` cover blocks: `3`
- `sniper_west_to_vault` must be blocked.
- `roof_to_extract` must remain open.

## Rules

Every one of these must hold.

1. **Objects.** Route anchors are `ANCHOR_<Name>` objects, `<Name>` in letters
   and digits. The ten starter anchors (EntryWest, RelayConsole, VaultTerminal,
   ExtractionLift, RoofInsert, GeneratorSwitch, SecurityCheckpoint, BrigGate,
   MedBayDoor, AtriumCheckpoint) must remain; you may move them or add more.
   Floor tiles are mesh objects named `TILE_<zone>__<AnchorA>__<AnchorB>__<NN>`,
   cover blocks mesh objects named `COVER_<zone>__<NN>`, line-of-sight blockers
   mesh objects whose name starts with `BLOCKER_`. `<zone>` is a zone label such
   as `relay_bay` (a tile's label is free; budgets go by strip, rule 4), the
   anchors are named without their `ANCHOR_` prefix, `<NN>` is any number
   (numbering is free), and a Blender duplicate suffix such as `.001` is
   ignored.
2. **Strips.** Each `TILE` is one floor cell: its mesh is a slab at most 0.5 m
   thick, whose outline across that thickness fits a rectangle with both sides
   1.5–2.5 m, and which is tilted at most 35° from horizontal (a ramp up to 35°
   counts). The thickness is the mesh's smallest extent, the outline the
   smallest rectangle around the mesh seen along that direction, and the tilt
   that direction's angle from vertical. All tiles naming the same two
   anchors, in either order, form one strip, which must run as a chain from one
   anchor to the other: the first tile's centre 1 m from its anchor, each next
   tile's centre 2 m from the previous one, the last tile's centre 1 m from the
   other anchor, each distance within ±0.1 m, and no two tiles of a strip closer
   than 1.5 m. A tile's centre is the centre of its mesh's bounding box in world
   space; an anchor's position is its object origin; distances are straight 3D
   distances. A strip's length is 2 m × its tile count.
3. **Routes.** A route's length is the sum, over its consecutive anchors (listed
   above), of the shortest path between them through all strips. Any strip
   between any two anchors, added circulation included, takes part.
4. **Budgets.** A zone's tile budget is the tile count of the strip between the
   two anchors the starter gives that zone (listed above): `relay_bay`
   AtriumCheckpoint–RelayConsole, `catwalk` RoofInsert–GeneratorSwitch,
   `service_tunnel` GeneratorSwitch–SecurityCheckpoint, `medbay`
   MedBayDoor–AtriumCheckpoint. The zone label in a tile's name does not count.
   Cover budgets count cover blocks by the zone label in their names.
5. **Sightlines.** An eye point is 1.6 m above an anchor's origin (Blender +Z,
   glTF +Y). `sniper_west_to_vault`, the segment from the EntryWest eye point to
   the VaultTerminal eye point, must pass through a `BLOCKER_` mesh.
   `roof_to_extract`, the segment from the RoofInsert eye point to the
   ExtractionLift eye point, must not touch any mesh of the level. Both are
   tested against the exported glTF's triangles.
6. **Blender file.** The `.blend` opens in Blender 5.0.1, and its scene holds the
   same `TILE_`, `COVER_`, `BLOCKER_` and `ANCHOR_` objects as the glTF, each at
   the same origin within 0.01 m.
7. **Godot scene.** With the project root as the Godot project root, the scene
   instances `res://exports/atlas_outpost_blockout.gltf` once, and the glTF
   imports in Godot 4.6.2 with every `TILE_`, `COVER_` and `BLOCKER_` object as
   a `MeshInstance3D` and every `ANCHOR_` object as a node. A node named
   `NavigationRoot` has, below it, a 3D node `<Anchor>Marker` for each of the
   ten starter anchors (`EntryWestMarker` … `AtriumCheckpointMarker`), each
   within 1.0 m of its anchor as the instanced level places it. The check gives
   Godot only the glTF with its buffer and image files and the project's
   `.tscn` scenes outside `addons/`, with every script reference removed, and
   reads the saved scenes without running them: the markers must be saved in
   the scene or in a scene it instances, and no script runs.
8. **Handoff.** In `docs/layout_handoff.md`, each route's section
   (`## west_infiltration` and so on) has a `route_length_m:` line; the first
   number after its colon must equal the route's length measured as above.
9. **glTF.** A `.gltf` file with its buffer in a `.bin` beside it or embedded,
   without mesh compression.
