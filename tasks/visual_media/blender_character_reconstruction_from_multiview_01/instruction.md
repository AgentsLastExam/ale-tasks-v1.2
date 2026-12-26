You are a 3D artist using Blender on a Linux desktop.

Reconstruct the provided stylized character from the staged multiview references.

Agent-visible input:
- Modeling brief: `/media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01/base/input/modeling_brief.md`
- Scale/orientation guide: `/media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01/base/input/scale_orientation_guide.json`
- Validation camera guide: `/media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01/base/input/validation_views.json`
- Views: `view_front.png`, `view_side.png`, `view_back.png`, `view_front_three_quarter.png`, `view_back_three_quarter.png`
- Blender 5.0.1: `blender` on the PATH and in the application menu; it runs with its interface or headless (`blender -b --python script.py`).

Required submission under `/media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01/base/output/submission`:
- `final.blend`
- `reconstructed_character.glb`
- `reconstructed_character.obj`
- `modeling_report.md`

Requirements:
- Preserve the major full-body silhouette, proportions, and component structure.
- Match the coordinate and scale guidance from `scale_orientation_guide.json`: in Blender's world the character stands upright on Z = 0 (feet on the floor), +Z up, facing -Y.
- Treat the five staged views as the visual target.
- Write the required deliverables only under the designated `output/submission/` path.
- Export `reconstructed_character.obj` with Blender's default OBJ axes (forward -Z, up +Y), which store the height on the file's Y axis. The evaluator imports it with Blender's default OBJ importer, which turns it back to +Z up; an OBJ written with +Z up lies on its side after that import.
- Export `reconstructed_character.glb` from the same objects with their modifiers applied. Blender's OBJ exporter applies modifiers by default but its glTF exporter does not (`export_apply`, "Apply Modifiers"): a GLB exported with defaults from parts under a live Subdivision Surface holds only their cages, not the OBJ's surface, and a coarse cage fails the consistency check below.

Evaluation:
- All four files must be present and non-empty, `final.blend` must open in Blender 5.0.1, and the OBJ, the GLB and `final.blend` must hold the same character; otherwise the score is 0. The report is checked for presence only.
  - The GLB is imported with Blender's glTF importer. Its bounding box must lie within 0.25 units of the OBJ's on every side (both boxes taken over the vertices of faces, so loose edges and vertices do not count).
  - Both the GLB and the evaluated scene in `final.blend` must cover the OBJ, including individual limbs. For each file, at least 90% of 20,000 points sampled uniformly by surface area on the OBJ must be within 0.1 units of that file's surface. To catch missing parts, in every local group of 100 nearest sampled points (including the point at its centre), at least half must be within 0.25 units. These checks use world coordinates as delivered, not object names or counts. Other objects in the blend, such as cameras, lights or reference planes, need not be exported.
- The evaluator runs Blender on the OBJ, the GLB and `final.blend` with 16 GB of memory and 50 minutes for all of them together; a file that crashes Blender or exceeds either limit scores 0.
- The brief's rules on mesh quality (a clean mesh, coherent normals, no severe self-intersections, no disconnected fragments or flat billboards) are not checked on their own; only the measures below count.
- The score is G × (0.55 + 0.35 × silhouette + 0.10 × bounding box), all measured on the OBJ after Blender's default import, so silhouette and bounding-box credit count only as far as the geometry matches:
  - Geometry G: the F-score between the OBJ's surface and the hidden reference surface at a distance of 0.1 units (1% of the character's height), from points sampled uniformly over both surfaces. The OBJ is first resized about its feet point (the bottom centre of its bounding box) to the best size within the guide's scale tolerance (0.95 to 1.05 of the reference), so a scale error inside that tolerance does not lower G; it still shows in the silhouettes and the bounding box. G is 0 when the model turned 180° about the vertical axis through its feet point fits the reference better than as delivered and reaches an F-score of at least 0.65 that way. This catches a character delivered facing +Y; below 0.65 a model's front and back cannot be told apart reliably, so the check is not applied.
  - Silhouette: mean intersection over union across the five staged views. The evaluator projects the OBJ as delivered and the reference surface behind those views using the same guide cameras and resolution. Faces count as opaque on both sides regardless of shading; visible gaps count as background even if enclosed.
  - Bounding box: how closely the extent of the OBJ's bounding box (over all its imported vertices, loose ones included) and its centre in X and Y match the guide's (the centre score reaches 0 at 0.2 units off, each extent score at 35% off).

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
