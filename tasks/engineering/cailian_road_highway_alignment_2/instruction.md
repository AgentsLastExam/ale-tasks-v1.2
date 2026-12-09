You are a civil engineer using FreeCAD with the Road workbench on Linux.

Design a horizontal alignment for Cailian Road and generate an unedited existing-ground profile along your own alignment.

Control points (metres; X is northing and Y is easting):
- Start: X = -52093.6660, Y = -5836.2683, listed Z = 5.5.
- End: X = -50855.6202, Y = -4142.4687, listed Z = 5.3.
- Connect both endpoints in XY. Profile Z comes from the supplied surface; the listed endpoint Z values are not additional surface-height constraints.

Design constraints:
- Minimum circular curve radius: 85.0 m.
- Minimum spiral length, if spirals are used: 25.0 m. Spirals are optional.
- Design speed: 30 km/h.
- Total alignment length: 1800.0 m to 2400.0 m.
- Alignment length divided by the straight-line distance between the specified control points must be at least 1.05.
- Include at least 2 horizontal curves.
- Elements join end to end and tangentially, without gaps or angle points: at every joint the ends meet within 1 mm and the directions within 0.1°.
- Stations are distances along the alignment, from 0 at the start; no station equations.
- The whole alignment lies on the supplied surface.

Environment and delivery:
- Run `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/software/open_road.sh` to start FreeCAD/Road with the task's compatibility patch and open `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/input/declared-survey-terrain.FCStd`. Create your Road Alignment using the workbench tools or its existing Python API.
- Road geometry uses metres; FreeCAD shapes and terrain Points/Faces use millimetres. The OBJ uses easting, northing, elevation in metres. Native terrain geolocation is configured.
- Save `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/output/alignment.FCStd` with exactly one Road Alignment, the unchanged supplied terrain as its only terrain, and one surface ProfileFrame placed in that alignment's Profiles group with the supplied terrain selected, so that the alignment holds exactly one surface profile.
- A saved `alignment.FCStd` holding objects whose Python classes come from outside FreeCAD's own workbenches and the Road workbench, such as a scripted object from a module of your own, scores 0.
- Profile elevations must be unedited ground heights: every profile point is the supplied surface's height at its station, and consecutive profile points are at most 0.25 m apart from station 0 to the alignment end.
- To create the raw surface profile, use Road's Create Profile Frame command, select your alignment and the supplied terrain, and recompute. The compatibility patch restores documents and refreshes linked surface profiles on recompute; it samples the surface at least every 0.25 m, including every 20 m station.
- Save `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/output/alignment_metrics.tsv` with columns exactly `Station`, `X`, `Y`, `Z`, all in metres. Include exactly one row for each of stations 0, 20, 40, ... and the actual alignment endpoint, each within 0.5 m; the final interval may be shorter than 20 m. X and Y are the alignment's point at that station, within 0.05 m, and Z is the ground elevation at that point. The native table-export adapter is `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/software/export_metrics.FCMacro`.
- After saving, run `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/software/export_metrics.FCMacro`. It exports `alignment_metrics.tsv` beside the saved drawing.

The public surface is a declared survey reconstruction. Read `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/input/TERRAIN_PROVENANCE.md` for source selection, units and boundaries. It is not claimed to be the recovered original Civil TIN. No solved route is supplied, and grading uses your own route against the provided fixed ground.

Keep work in `/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.