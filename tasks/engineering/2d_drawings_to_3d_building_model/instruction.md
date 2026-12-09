You are a BIM modeler using Blender to build the Betonwerk Katzenberger
building in 3D, given the architectural drawings of the project.

The building is a Bavarian concrete-plant complex with two main parts:
  - a wide, low workshop Hall housing three prefabricated workshop modules
    (one of them the Hostel) and a Foodcourt
  - a tall narrow Tower attached at one end

## Inputs
All input materials are under:
  /media/user/data/agenthle/engineering/2d_drawings_to_3d_building_model/base/input

Required files:
- README.md — natural-language task brief
- output_contract.json — machine-readable spec (file names, formats,
  coordinate convention, required geometry components)
- architectural_drawings/*.pdf — 6 drawings (three Hall floor plans, the Tower's
  floor plans and section, a partial elevation and facade section of the Hostel
  module, and a concept diagram)
- 3D Snapshot.png — rendered preview of the finished building
- base_model.obj — footprint-only positioning anchor: the convex outline of
  everything built at ground level, not the outline of the Hall

## Software
Blender 4.5 is installed at /opt/blender-4.5.1/blender. GUI and scripting
workflows are both allowed; rendering and evaluation work on a CPU.

## What You Must Do
- Read README.md and output_contract.json. Open the PDFs and import
  base_model.obj into Blender for the ground-level outline and axis orientation.
  Keep the dimensions, orientation and ground-floor elevation.
- Build the geometry (Hall + Tower + facades + structural framing +
   modules + mezzanines + glass curtain wall).
- The snapshot is a render of the finished model. Where heights or massing in
  the drawings disagree with the snapshot, follow the snapshot; take the plan
  layout from the drawings, except where drawn walls extend beyond the outline
  of base_model.obj: there the outline wins (structural members may project
  beyond it, as the snapshot shows).
- Deliver /media/user/data/agenthle/engineering/2d_drawings_to_3d_building_model/base/output/model.obj (Wavefront OBJ ASCII) and
   /media/user/data/agenthle/engineering/2d_drawings_to_3d_building_model/base/output/model.blend (Blender native). Both must contain the same
   evaluated geometry, including applied modifiers and instances.
   Mesh organization, object names and triangulation are unrestricted.
   The model is what Blender renders: objects disabled for rendering are not
   part of it and must not be exported; objects hidden only in the viewport
   are part of it.
   Pack linked geometry so the saved project reopens independently.

## Hard Constraints
- Do not output any `.dwg` (evaluator cannot read DWG; forbidden).
- Units = millimeters. +X east, +Y north, +Z up; ground-floor elevation is z=0.
- Common X/Y translation of the complete model is allowed. Evaluation centers
  the views independently; absolute horizontal origin is not scored. Relative
  placement of Hall, Tower, structure and workshop modules remains required.
- Reproduce the Hall/Tower proportions, floor levels,
  Tower placement, the solid north Hall facade, the open south structural frame,
  the Tower curtain-wall mullions, workshop-module placement, and the four
  elevation silhouettes. Materials and textures are not scored.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
