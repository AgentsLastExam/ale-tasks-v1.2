# Betonwerk Katzenberger architectural reconstruction

Reconstruct the workshop Hall and the Tower from the six architectural
PDFs and the supplied 3D snapshot. This is a complete architectural model at
LOD 200–300, including the building shell, structure, facade and internal
workshop modules. Furniture, annotations and surrounding landscape are excluded.

Use Blender 4.5 on Linux, installed at `/opt/blender-4.5.1/blender`. Both the
graphical editor and scripts are allowed. Import `base_model.obj` with +Y forward
and +Z up. It contains positioning lines, not the completed building: its closed
footprint polyline is the convex outline of everything built at ground level, not
the outline of the Hall. Preserve
its axis orientation and millimeter dimensions; +X is east, +Y north, +Z up.
Ground-floor elevation is z=0. A common X/Y translation of the complete building
is allowed; the renderer centers its views independently. Relative component
placement and orientation are scored, not the absolute horizontal origin.
Any legacy `.3dm` copy of this same anchor is optional and requires no Rhino.

## Required building features

- The workshop Hall, roughly 38 m east–west by 58 m north–south and 11.8 m high.
- A continuous solid north Hall wall with metal-panel cladding.
- An open south structural frame, with the Hall interior visible through it.
- The Hall ceiling near 11,820 mm and partial mezzanines near 4,030, 6,130 and
  7,830 mm, following the drawings.
- Three workshop modules, one of them the Hostel, in the locations and
  orientations shown in the Hall ground-floor drawing.
- The tall narrow Tower at the north-eastern end, about 15 by 9 m in plan, with a
  stair annex on its east side.
- Tower slabs, circulation core, curtain-wall glass and mullions, and the metal
  cap above the curtain wall. Follow the Tower drawing (Tower_Layout.pdf: its
  floor plans and section).

Use the drawing dimensions to resolve details. The snapshot is a render of the
finished model: where heights or massing in the drawings disagree with the
snapshot, follow the snapshot; take the plan layout from the drawings, except
where drawn walls extend beyond the anchor's outline: there the outline wins. The
snapshot also shows structural
members projecting beyond the enclosed Hall; the anchor is not a requirement to
clip every component to a rectangular bounding box.

## Deliverables

Save `model.obj` and `model.blend` in the output directory specified in the task
prompt. The OBJ must contain actual polygon geometry in millimeters, +Z up.
The Blender file must reopen with the same evaluated surfaces, including
modifiers and instances. Pack external geometry dependencies. Object names,
object counts, polygon counts and triangulation are unrestricted. The two
representations must contain the same evaluated geometry. The model is what
Blender renders: objects disabled for rendering are not part of it and must not be
exported; objects hidden only in the viewport are part of it. Do not submit DWG files.

Materials and textures are outside the required scope. Equivalent architectural
geometry and different mesh organization are acceptable. The complete model
must reproduce the proportions, floor levels, relative placement, facade
features and elevation silhouettes shown in the drawings and the snapshot.
