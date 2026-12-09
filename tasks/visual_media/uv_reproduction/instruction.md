You are a 3D artist using Blender.

Your task is to reproduce the UV unwrap and textured material appearance of the provided model.

Official input, in `/media/user/data/agenthle/visual_media/uv_reproduction/uv_reproduction_anime_singing_girl/input`:
- White model OBJ: `singing_raw.obj` (no texture coordinates, no materials)
- Target UV layout: `reference_images/target_uv_layout.png`, every face's edges drawn on a 1024 × 1024
  image, a texture coordinate (u, v) at pixel (u × 1023, (1 − v) × 1023), so v points up as in OBJ
- Reference renders of the textured target model, with a transparent background:
  `reference_images/front.png`, `back.png`, `left.png`, `right.png`, `top_front.png`, `bottom_front.png`

Required submission:
- `/media/user/data/agenthle/visual_media/uv_reproduction/uv_reproduction_anime_singing_girl/output/submission/singing.obj`,
  naming its material library with `mtllib` and its material with `usemtl`
- `/media/user/data/agenthle/visual_media/uv_reproduction/uv_reproduction_anime_singing_girl/output/submission/material.mtl`,
  whose `map_Kd` names the base colour texture
- textures referenced by your material under
  `/media/user/data/agenthle/visual_media/uv_reproduction/uv_reproduction_anime_singing_girl/output/submission/textures`,
  by paths relative to `material.mtl`, in any common image format up to 16384 × 16384 pixels

Keep the model's geometry: the vertex positions and faces of `singing_raw.obj`. Their order, a
translation, a uniform scale and the export's axis convention do not matter, and the six-sided
face may be split into triangles.

Blender 5.0.1 is installed and on PATH as `blender`. The machine has no network.

How the evaluator scores the submission (0 to 1):
- If `singing.obj` is missing, has no texture coordinates or is not the input mesh, the score is 0.
  If the material library it names or a readable `map_Kd` texture is missing, appearance scores 0
  and the UV layout is still scored.
- UV layout, half of the score: the share of face corners whose texture coordinate lies within 2
  pixels of the 1024-pixel layout image (2/1024 in UV units) of its target coordinate. Where the
  layout cannot tell corners apart, every matching assignment counts: the six-sided face, an island
  of its own, may have its corners' coordinates turned or mirrored around it.
- Appearance, the other half. The evaluator draws your texture coordinates and `map_Kd` texture on
  the input mesh and renders the six views exactly as the reference renders were made; the MTL's
  colours, illumination model and other statements do not change the render. A model pixel (one
  the reference render covers) matches when its colour is within 15 (CIE76 ΔE) of the reference
  render's. If, averaged over the six views, fewer than 75% of the model pixels match, appearance
  scores 0. Otherwise appearance is 0.3 × a render score (0 at 75% matching, 1 from 95%) plus 0.7
  × the share of YES from a visual reviewer who compares the six views side by side: is the
  texture placement and orientation correct, are the reference material appearance and colour
  palette preserved, and are obvious UV seams, stretching and texture artifacts absent.

The renders are made with Blender 5.0.1's Workbench engine, its default view transform (AgX),
studio lighting, colour from the texture, shadows at intensity 0.2, no cavity or outline, FXAA,
1024 × 1024 pixels; every material metallic 0, roughness 0.5, specular 0.5. The OBJ is imported
with Blender's default axes (forward −Z, up Y). A perspective camera with a 55 mm lens and a 36 mm
sensor aims at the centre c of the mesh's bounding box from distance d = 2.8 × the bounding box's
largest side, placed at c + d × (sin a · cos e, −cos a · cos e, sin e) for azimuth a and elevation
e: front 0° and 18°, back 180° and 18°, left 90° and 18°, right 270° and 18°, top_front 0° and
45°, bottom_front 0° and −18°.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
