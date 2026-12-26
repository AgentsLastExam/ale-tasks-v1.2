You are a civil engineer using FreeCAD with the Road workbench on Linux.

Design a horizontal alignment for Cailian Road and generate an unedited existing-ground profile along your own alignment.

Control points (metres; X is northing and Y is easting):
- Start: X = -52093.6660, Y = -5836.2683, listed Z = 5.5.
- End: X = -50855.6202, Y = -4142.4687, listed Z = 5.3.
- Connect both endpoints in XY (within 0.5 m of each control point). Profile Z comes from the supplied surface; the listed endpoint Z values are not additional surface-height constraints.

Design constraints:
- Minimum circular curve radius: 85.0 m.
- Minimum spiral length, if spirals are used: 25.0 m. Spirals are optional.
- Design speed: 30 km/h.
- Total alignment length: 1800.0 m to 2400.0 m.
- Alignment length divided by the straight-line distance between the specified control points must be at least 1.05.
- Include at least 2 horizontal curves.
- Elements join end to end and tangentially, without gaps or angle points: at every joint the ends meet within 1 mm and the directions within 0.1°.
- Stations are distances along the alignment, from 0 at the start; no station equations.
- The whole horizontal trace must lie inside the supplied mesh in plan. In the saved drawing the placed edges must overlay that same survey route on the geolocated mesh, within 1 mm in XY. Correct coordinates in the table alone do not establish this.

Environment and delivery:
- Open `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/input/declared-survey-terrain.FCStd` in FreeCAD/Road with the supplied compatibility patch. `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/software/open_road.sh` does both; an equivalent launch is also fine. Create the alignment and linked profile using the workbench tools or their Python API.
- Road geometry uses metres; FreeCAD shapes and terrain Points/Faces use millimetres. The OBJ uses easting, northing, elevation in metres. Native terrain geolocation is configured. Road normally places an alignment at its start in the drawing. The patched PI tool (`Alignment.from_pis`) defaults to a start-relative, swapped system. If building from elements or choosing another system, check the local origin and axis order so the shape isn't offset a second time. No particular setting is required.
- Save `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/output/alignment.FCStd` with exactly one Road Alignment, the unchanged supplied terrain as its only terrain, and exactly one Road ProfileFrame. Place the frame in that alignment's Profiles group with the supplied terrain selected, so that the alignment holds exactly one surface profile.
- A saved `alignment.FCStd` holding objects whose Python classes come from outside FreeCAD's own workbenches and the Road workbench, such as a scripted object from a module of your own, scores 0.
- Profile elevations must be unedited ground heights: every stored point must match the supplied surface at its station within 0.01 m. Include both station 0 and the traced alignment end; stations must increase with no gap over 0.25 m.
- In the GUI, use Road's Create Profile Frame command, select your alignment and the supplied terrain, and recompute. The compatibility patch restores documents and refreshes linked surface profiles on recompute; it samples the surface at least every 0.25 m, including every 20 m station.
- Export `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/output/alignment_metrics.tsv` from the saved alignment and surface profile. Use columns exactly `Station`, `X`, `Y`, `Z`, all in metres. Include exactly one row for each of stations 0, 20, 40, ... and the actual alignment endpoint, each within 0.5 m; the final interval may be shorter than 20 m. X and Y are the alignment's point at that station, within 0.05 m, and Z is the ground elevation at that point.
- `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/software/export_metrics.FCMacro` writes the table beside the saved drawing. Equivalent native exports are accepted. The drawing must reopen and support regenerating the table without repairs. The verifier runs the native export again and checks the delivered values at the reported stations, not the launch command or byte-for-byte formatting. Table heights are scored against the ground as described below.

Assessment:
- Both files must be usable on a fresh open. The native objects, unchanged terrain, placed geometry, surface coverage, stored profile, control points, continuity, distance stationing, traced length, length ratio and curve count are prerequisites. So are the ordered TSV headers, finite values, complete station grid including the end, and matching XY. Failure of a prerequisite scores 0. Surface coverage is checked at joints and at samples no more than 0.25 m apart, as well as at profile and table stations.
- After these checks, 20 points are proportional to the fraction of curves meeting the radius minimum, 20 to the fraction of spirals meeting the length minimum (all 20 if none), and 40 to the fraction of TSV heights within 0.2 m of the ground, including both endpoints. Formatting earns 10 for the required headers and 10 if **every interval except the final one** is within 0.5 m of 20 m. This interval test is separate from the tolerance on each station.
- The score is divided by 100 and rounded to two decimals. Partial credit or a rounded full score does not waive the design constraints. The speed is a design premise, not a separate report or metadata field.

The public surface is a declared survey reconstruction. Read `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/input/TERRAIN_PROVENANCE.md` for source selection, units and boundaries. It is not claimed to be the recovered original Civil TIN. No solved route is supplied, and grading uses your own route against the provided fixed ground.

Keep work in `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
