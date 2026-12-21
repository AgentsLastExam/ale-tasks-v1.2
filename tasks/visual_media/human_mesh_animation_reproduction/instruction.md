You are a 3D artist using Blender 5.0.1 on Linux.

Rig and animate the provided human mesh so it matches the motion shown in the reference video.

Agent-visible inputs:
- Mesh: `/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base/input/character.obj`
- Material sidecar: `/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base/input/character.mtl`
- Reference motion video: `/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base/input/reference.mp4`

Required submission:
- Save the Blender scene to `/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base/output/submission/final.blend`
- Export exactly 60 OBJ frames to `/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base/output/submission/mesh_seq`
- Use frame names `frame_0001.obj` through `frame_0060.obj`

Requirements:
- Animate at 30 fps.
- Export frames 1..60 inclusive.
- Preserve the character identity, proportions, topology, and overall geometry while reproducing the motion. Include the body, hair, eyes, eyebrows and eyelashes in the scene and in every OBJ. Export one complete character, not scene helpers; its total surface area may exceed `character.obj`'s by at most 10%. Keep the input mesh connectivity in the editable character. Joining or renaming objects, reordering vertices/faces, splitting at input UV or normal seams, triangulating quads and exporting evaluated subdivision are fine. Do not replace the mesh with disconnected faces.
- The OBJ frames use the same coordinate system and units as `character.obj`.
- In `final.blend` the character is deformed by an armature (Armature modifier) whose animation is keyframed within frames 1..60, the scene uses `character.obj`'s units (it is not built in other units and rescaled on export), and each OBJ frame is that scene exported at that frame. The evaluator opens `final.blend` in Blender 5.0.1 with Python auto-execution disabled and compares the scene with your OBJ frames, so the deformation must not depend on Python scripts or Python drivers, and `final.blend` must not link data from other files.
- The keyed rig must materially change the body's pose, not just move a rigid object or accompany vertex animation. Keys on rig controls and NLA keys mapped into the shot count. Corrective shape keys and bone-parented accessories are allowed. The evaluator compares sampled poses with and without the active rig modifiers, ignoring rigid placement. Both the non-rigid body motion and the change in modifier effect must exceed numerical noise (0.02 mm RMS). The latter must also exceed 5% of that body motion. This checks rig functionality, not pose accuracy.
- The complete sequence must match the character evaluated with viewport or render settings. Keep enough export precision to distinguish nearby vertices and stay within 2 mm of the scene. For a reordered base mesh, preserve the input's rest geometry so its connectivity can be identified independently of the pose at frame 1.

Grading: The required files, complete character, area limit, working rig and scene/export agreement are prerequisites for credit. Motion credit measures improvement over leaving the input still. It compares absolute 3D surfaces in the input coordinates at each corresponding frame, averaging across the shot. A matching silhouette alone is not enough; position, depth and timing matter. No particular skeleton or joint angles are required. Continuity and corresponding-body-vertex errors are diagnostics, not separate points.

Software: Blender 5.0.1 (`blender`, installed in `/opt/blender-5.0.1`) with the MPFB 2.0.18 add-on enabled (MakeHuman's base mesh, rigs and skin weights); ffmpeg and ffprobe; Python 3.12 (`python`) with NumPy, SciPy, OpenCV, imageio (with ffmpeg), Pillow, Matplotlib, MediaPipe 0.10.14 and CPU-only PyTorch with torchvision. MediaPipe's legacy `mp.solutions.pose` works at every model complexity, and its Tasks API pose landmarker models are `/opt/models/mediapipe/pose_landmarker_full.task` and `/opt/models/mediapipe/pose_landmarker_heavy.task`; torchvision's COCO Keypoint R-CNN weights are in its cache, so `keypointrcnn_resnet50_fpn(weights="COCO_V1")` loads them. The machine has no network.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
