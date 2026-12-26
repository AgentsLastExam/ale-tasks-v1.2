You are a robotics-focused 3D scene artist using Blender.

Your task is to reconstruct a tabletop robotic-manipulation workspace from staged assets.

Agent-visible inputs:
- Export contract: `/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/input/export_spec.json`
- Floor plan: `/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/input/floor_plan.png`
- Reference render: `/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/input/reference_render.png`
- Mesh assets: `/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/input/meshes`

Software:
- Blender 5.0.1 is installed (`blender`); it runs with its interface or headless (`blender -b --python script.py`).
- Python 3.12 (`python`) has NumPy, SciPy, Pillow and OpenCV. The machine has 8 CPUs and no network.

Required outputs under `/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base/output`:
- `scene.blend`
- `verification_render.png`
- `mustard_bottle.obj`
- `mug.obj`
- `potted_meat_can.obj`
- `full_scene.obj`

Requirements:
- Use the floor plan for explicit spatial values and camera setup
- Infer rotations, materials, and lighting from the reference render
- Keep the coordinate system z-up and 1 Blender unit = 1 meter
- Save the rendered image as `verification_render.png`

Conventions:
- Camera: `reference_render.png` was rendered at 1920 x 1080 by an orthographic camera at (0, 0, 2) looking straight down (image x along world +x, image up along world +y) with an orthographic scale of 2.2, which shows the whole table. This framing replaces the floor plan's scale of 1.6; a scene camera with the floor plan's 1.6 is also accepted. Make this camera the scene's active camera.
- Meshes: the supplied OBJ files are z-up in metres (in Blender's OBJ importer: Up Axis Z, Forward Axis Y). `table.obj` is already modelled in place, centred on the origin with its top surface at z = 0.42; use it where it is. Each prop is its supplied scan, unscaled, as one mesh object named after its export file: `mustard_bottle`, `mug`, `potted_meat_can`.
- Prop materials: each prop's surface colour is its supplied scan texture (`texture_map.png` through the scan's UV map). Global colour adjustments of that texture are fine (brightness, contrast, hue, saturation, curves, ambient occlusion), and so are shading settings such as roughness or metallic; painting or projecting the reference render, or any other image, onto a prop earns no appearance credit for that prop.
- Height: the floor plan's z = 0.44 is the height of each scan's origin; the props stand on the tabletop. Either reading is accepted: each prop's lowest point must lie between z = 0.415 and 0.445.
- `verification_render.png` is a render of the saved `scene.blend` from its active camera with its own render settings. For both the camera check and still verification, show the tabletop and the props placed on it; the camera's near and far planes must not cut through or exclude them. The 1.6 m framing may crop the ends of the table. Use enough resolution and samples to reproduce the small objects and their shadows.
- Keep every file the scene uses (textures, images) under `input/` or `output/`, or pack it into the blend: the evaluator receives only `output/` and puts its own copy of `input/` beside it, at the same paths.
- The OBJ files hold world coordinates, z-up in metres (Blender's OBJ exporter with Up Axis Z, Forward Axis Y). Each prop's file holds that prop alone; `full_scene.obj` holds the table and the three props. Materials (MTL files) and triangulation are up to you.

Evaluation (a score from 0 to 1):
- The evaluator opens `scene.blend` in its own Blender 5.0.1 without running any script or add-on it contains, and removes every driver and all animation data from it before measuring (every property keeps the value saved in the file). A blend Blender cannot open scores 0.
- Geometry (30%), measured on each prop's mesh in world space, however its transform is stored. A prop counts only if its geometry is the supplied scan, rigidly placed and unscaled:
  - Position (15%), eleven equal checks: x and y of each scan's origin within 2 cm of the floor plan; each prop's lowest point between z = 0.415 and 0.445; the table, whose supplied surface must be present in place (within 3 mm) among the scene's rendered objects; and the scene's active camera: orthographic, at (0, 0, 2) within 1 cm, looking straight down with image x along world +x (within 1 degree), showing 2.2 m (or the floor plan's 1.6 m) across a 16:9 frame (within 1%), with no lens shift.
  - Rotation (10%): each prop upright (within 8 degrees) and turned as the reference render shows it (yaw within 8 degrees).
  - Exports (5%): each prop's OBJ holds that prop's geometry as it is in the scene (95% of its vertices within 2 mm and the reverse) and nothing else (its bounding box within 2 cm of the prop's). `full_scene.obj` covers at least 95% of each of the four objects' scene vertices within 2 mm; separate surroundings such as a floor are allowed. In all four files, faces must reproduce each required object's surface: at least 95% of area samples within 2 mm in both directions, per object. Vertex order, duplicated seams and equivalent triangulations do not matter.
- Still verification: the evaluator renders the active camera with square pixels, the active view layer, scene colour management, no compositor, sequencer, stamps or render border, and a longest side capped at 960 pixels (whole percentage steps). Cycles uses the CPU, denoising and up to 64 samples without a time limit or layer sample override; EEVEE uses up to 64 samples. Workbench is retained; other engines fall back to Cycles. In addition to the whole-frame check below, aspect ratios must agree within 1%. At the check render's resolution, after light smoothing, mean CIE76 differences must be at most 5 over each projected prop box and 2.5 over the tabletop box. To catch local changes, the maximum patch mean there must be at most 9 (square side 1/60 of the image width, rounded, at least 8 pixels). A clipped workspace or a mismatch fails still verification, not the independent export or prop pose checks.
- Appearance (70%), measured on the evaluator's own render of `scene.blend`: Cycles on the CPU, 64 samples, denoised, Blender's default light paths, at the reference framing above; only the three props and the table are visible (the table being every rendered object that lies within its footprint, x within 0.41 m and y within 0.61 m of the origin and z below 0.43 m; every other object is hidden, emissive meshes included), lit by the scene's light objects and world, in the scene's colour management (view transform, look, exposure). Appearance counts only if `verification_render.png` matches the evaluator's render of the scene from its active camera with the scene's render settings, without the compositor or the sequencer (a mean colour difference of at most 2 CIE76 units with both images reduced to 240 pixels wide); otherwise it is 0. Four equal parts of 17.5%, each with full credit up to a first threshold, none from a second and linear between, against `reference_render.png`:
  - Colour: for each prop, the CIEDE2000 difference between its mean colour in the render and in the reference: full up to 3, none from 12.
  - Table: the open tabletop away from the props, its mean colour (a*b* distance) and its brightness (L* difference), half each: full up to 1.5, none from 6.
  - Shadows: match the main shadow visible beside each prop. The target is a proxy from a reconstruction of the reference lighting, not a direct measurement from the single PNG. For both scenes the evaluator compares tabletop luminance with and without props. Within 15 cm of each prop's centre, the darkening-weighted centre of the region at or above half the peak darkening defines direction and reach from the prop's centre. Direction earns full credit within 20 degrees and none from 50 degrees, multiplied by a darkness score (full up to 1.6 times the target peak, none from 3 times). A shadow with less than 40% of the target peak or reach earns nothing.
  - Similarity: for each prop, the structural similarity (SSIM) of its pixels' lightness with the reference, aligned on the prop: full from 0.85, none at 0.45 or below.
  A prop missing from the render, or whose geometry is not the supplied scan, earns no appearance credit. The props and the table must be lit by the scene's lights and world: one that keeps more than a quarter of its brightness when every light is hidden and the world is black (an emissive surface) earns none either. A prop also earns none unless its surface colour is its supplied scan texture: the evaluator renders the prop's surface colour from the scene at 0.29 mm a pixel (Cycles' Diffuse, Glossy and Transmission Color passes added, which no light affects, with every Principled BSDF's metallic, specular, transmission, coat, sheen and subsurface weights set to 0 for this render, so its base colour is measured whole however metallic or glossy it is), renders its own copy of the scan with the supplied texture at the same pose the same way, and compares their fine detail (features of 0.2 to 0.9 mm, finer than the reference render's 1.15 mm pixels): in each 7 mm square of the prop, an affine colour transform of the scan's detail (any gain, offset and mixing of the colour channels, fitted per square) must explain the prop's, and the median share explained over the squares must be at least 0.65 (in the evaluator's own tests, scan textures with such adjustments, made fully metallic, on decimated meshes or resized to 1024 pixels scored 0.84 to 1, and the reference render projected onto a prop, metallic or not, at most 0.48).

  Fine detail alone is not enough: mixing a projected image into any prop shader also disqualifies that prop. The evaluator checks the decoded images feeding the surface colour, including through node groups. Keep the scan's texture layout when resizing or grading an image; on a coarse grid a global colour fit must explain at least 90% of each nonconstant colour image's variation. For strong grades or ambient occlusion, applying adjustments in the shader leaves the original scan identifiable. File names, packing, unconnected images and maps used only for shading parameters such as roughness do not determine this check.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
