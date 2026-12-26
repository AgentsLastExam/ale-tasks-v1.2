# Task: Build a Multi-Route Graybox Level for Blender + Godot

Use Blender 5.0.1 and Godot 4.6.2 to finish the `Atlas Outpost` starter project.
Deliver a reviewable graybox, not a playable game. Small floor seams and
shared junctions are fine. No navmesh, physics, or gameplay scripts are needed.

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
   distances. Limits are inclusive (0.00001 m export rounding allowance).
   A strip's length is 2 m × its tile count, not physical walking distance.

   Leave a clear passage along every strip. The check sweeps the chain in
   horizontal slices up to 0.25 m long. The nominal width is the shorter
   outline side of the narrower adjacent tile. In each slice leave a gap at
   least 0.5 m wide, anywhere across the lane, free of non-tile triangles
   from 0.4 to 1.6 m above the interpolated chain. For unprefixed landing
   pads (vertical span ≤0.5 m, both horizontal spans ≥1.5 m) the band starts
   at 0.6 m to allow ramp joins. This checks obstruction, not continuous
   walkability or collision between strips.
3. **Routes.** A route's length is the sum, over its consecutive anchors (listed
   above), of the shortest path between them through all strips. Any strip
   between any two anchors, added circulation included, takes part.

   On at least one shortest roof itinerary, keep every anchor and tile centre
   through SecurityCheckpoint at least 2 m above ExtractionLift. Descend
   after the checkpoint, on the way to extraction. Allow up to 0.5 m of
   downward variation from the running high before the checkpoint, and up to
   0.5 m of upward variation from the running low afterwards. Ramps, steps
   and intermediate landings are welcome: on each roof step the absolute
   change in height must be ≤ the 3D step distance × sin(35°) + 0.1 m.
4. **Budgets.** A zone's tile budget is the tile count of the strip between the
   two anchors the starter gives that zone (listed above): `relay_bay`
   AtriumCheckpoint–RelayConsole, `catwalk` RoofInsert–GeneratorSwitch,
   `service_tunnel` GeneratorSwitch–SecurityCheckpoint, `medbay`
   MedBayDoor–AtriumCheckpoint. The zone label in a tile's name does not count.
   Cover budgets count cover blocks by the zone label in their names.
   Place them alongside circulation, not out in space. Each counted block
   must span ≥0.5 m vertically and ≥0.5 m along at least one horizontal
   world axis. Its height range must include 0.5 m above a point on a strip
   connected to ExtractionLift; its convex footprint must be within half
   that lane's width plus 1.5 m of the point in plan. The extra space
   allows unmodelled graybox shoulders.
5. **Sightlines.** An eye point is 1.6 m above an anchor's origin (Blender +Z,
   glTF +Y). `sniper_west_to_vault`, the segment from the EntryWest eye point to
   the VaultTerminal eye point, must pass through a `BLOCKER_` mesh.
   `roof_to_extract`, the segment from the RoofInsert eye point to the
   ExtractionLift eye point, must not touch any mesh of the level. Both are
   tested against the exported glTF's triangles.
6. **Blender file.** The `.blend` opens in Blender 5.0.1, and its scene holds the
   same `TILE_`, `COVER_`, `BLOCKER_` and `ANCHOR_` objects as the glTF, each at
   the same origin within 0.01 m. Their evaluated world-space surfaces must
   match within 0.01 m too, and preserve both sightline results. The check
   compares bounds and surface samples in both directions, not mesh indices;
   equivalent transforms, modifiers and triangulations are fine.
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
   the scene or in a scene it instances, and no script runs. Keep a valid
   `project.godot` for Godot 4.6 (`config_version=5`). The starter descriptor
   is sufficient; no main scene is required. Settings are checked separately
   as inert data (ordinary literals, arrays, dictionaries, math variants and
   input events, not custom objects/resources). A clean descriptor is used
   for scene checks.
8. **Handoff.** In `docs/layout_handoff.md`, each route's section
   (`## west_infiltration` and so on) needs a `route_length_m:` line or a
   key/value table row. The first number in the value must match the measured
   length within 0.05 m. These three lengths are mandatory. You may omit or
   leave blank `relay_cover_count`, `atrium_cover_count`, `extraction_cover_count`
   and `service_tunnel_tile_count`. If filled, the first number in each value
   must equal the corresponding exported mesh count under rule 4 (relay means
   `relay_bay`; the tunnel uses the unordered anchor pair, not tile labels).
   Notes are optional and unscored. Geometry budgets apply regardless of the handoff.
9. **glTF.** Export static glTF 2.0 geometry in the default scene as triangles,
   triangle strips or fans. Use a `.gltf` file with its buffer in a `.bin`
   beside it or embedded. No mesh compression, required extensions or sparse
   geometry accessors. Measure the saved poses, not animations or scripts.
