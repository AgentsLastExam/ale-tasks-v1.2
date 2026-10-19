You are a 3D artist using Blender 4.3 on a Windows VM.

Rig and animate the provided human mesh so it matches the motion shown in the reference video.

Agent-visible inputs:
- Mesh: `C:\Users\User\human_mesh_animation_reproduction\base\input\character.obj`
- Material sidecar: `C:\Users\User\human_mesh_animation_reproduction\base\input\character.mtl`
- Reference motion video: `C:\Users\User\human_mesh_animation_reproduction\base\input\reference.mp4`

Required submission:
- Save the Blender scene to `C:\Users\User\human_mesh_animation_reproduction\base\output\submission\final.blend`
- Export exactly 60 OBJ frames to `C:\Users\User\human_mesh_animation_reproduction\base\output\submission\mesh_seq`
- Use frame names `frame_0001.obj` through `frame_0060.obj`

Requirements:
- Animate at 30 fps.
- Export frames 1..60 inclusive.
- Preserve the character identity, proportions, topology, and overall geometry while reproducing the motion.
