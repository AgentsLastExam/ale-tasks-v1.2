You are a BIM modeler using Blender to build the Betonwerk Katzenberger
building in 3D, given the architectural drawings of the project.

The building is a Bavarian concrete-plant complex with two main parts:
  - a wide, low workshop Hall housing three prefabricated workshop modules
  - a tall narrow residential Tower (Hostel) attached at one end

## Inputs
All input materials are under:
  /home/user/2d_drawings_to_3d_building_model/base/input

Required files:
- README.md — natural-language task brief
- output_contract.json — machine-readable spec (file names, formats,
  coordinate convention, required geometry components)
- architectural_drawings/*.pdf — 6 drawings (Hall plans + Tower plan +
  Hostel elevation/section + Diagram)
- 3D Snapshot.png — rendered preview of the finished building
- base_model.obj — footprint-only positioning anchor

## Software
Blender 4.5 is installed at /opt/blender-4.5.1/blender. GUI and scripting
workflows are both allowed; rendering and evaluation work on a CPU.

## What You Must Do
- Read README.md and output_contract.json. Open the PDFs and import
  base_model.obj into Blender for the Hall footprint and axis orientation.
  Keep the dimensions, orientation and ground-floor elevation.
- Build the geometry (Hall + Tower + facades + structural framing +
   modules + mezzanines + glass curtain wall).
- Deliver /home/user/2d_drawings_to_3d_building_model/base/output/model.obj (Wavefront OBJ ASCII) and
   /home/user/2d_drawings_to_3d_building_model/base/output/model.blend (Blender native). Both must contain the same
   evaluated geometry, including applied modifiers and instances.
   Mesh organization, object names and triangulation are unrestricted.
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
