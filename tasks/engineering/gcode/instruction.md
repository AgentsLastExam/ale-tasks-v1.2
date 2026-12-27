You are a CAM engineer. Plan and program roughing and finishing for workpiece
**125162_319** using FreeCAD CAM and the supplied original tool library.

## Inputs

- `/media/user/data/agenthle/engineering/gcode/125162_319/input/blank.FCStd`: original machining surfaces, stock and toolcontrollers,
  with no machining operations.
- `/media/user/data/agenthle/engineering/gcode/125162_319/input/tool-library/`: the original cutters, shanks and holders.
- `/media/user/data/agenthle/engineering/gcode/125162_319/input/geometry/`: converted original geometry, face display metadata and
  source coordinate correspondence. The CAM Job's models hold the machining
  surfaces (see the required shape below); the separately labeled external
  geometry is a reference. Open machining surfaces are intentional and need not
  be joined into a closed solid.
- `/media/user/data/agenthle/engineering/gcode/125162_319/input/125162_319.jpg`: original workpiece image.

## Work and delivery

- Copy `blank.FCStd` to `/media/user/data/agenthle/engineering/gcode/125162_319/output/machining.FCStd` and work on this copy.
- For interactive editing, open it with `python3 /media/user/data/agenthle/engineering/gcode/125162_319/software/open_cam.py /media/user/data/agenthle/engineering/gcode/125162_319/output/machining.FCStd`.
  This enables the original tool bindings and native CAM editing. FreeCAD scripting
  with the same bindings is also supported.
- Remove the bulk material and finish the required surfaces. You may combine
   roughing and finishing in one toolpath or use separate operations. The replay
   checks the motions, cutting parameters and resulting shape, not operation names
   or the number of passes.
- Choose your cutting parameters and tool mounting. Use only the supplied
   original cutters, shanks and holders. Do not change the
   original target or stock, or introduce a new cutter. Preserve the original tool
   identities and job setup, including the linked models and their placements. Different
   controllers may use the same tool number with different feeds but must agree on the
   original hardware and mounting. Adjust `OriginalAssembly.Mount.Overhang` only within
   supported reach: the greater of the supplied overhang and the top of the modeled
   cutter/shank in tip coordinates. If the supplied mount leaves a gap without a shank
   solid, the replay checks that space at the original shank diameter.
- Complete the machining without gouging the target, colliding with the shank or
   holder, or running rapid moves through remaining material.
- The required shape is the faces of the CAM Job's `Machining197` model (shown orange),
   machined from the single +Z setup: the expected remaining stock is the original stock
   cut down to them, including the through-depth corner chamfers. Faces of the
   `Machining548` model that lie under `Machining197` faces
   are check surfaces only: they must not be gouged, and the stock above them stays.
- The remaining stock is compared with the expected one in both directions: where expected
   surface is missing, and where the stock has surface the expected one does not have. The
   smaller directional share within 0.3 mm counts 70% and that within 2.0 mm counts 30%, computed
   separately for the stock surface inside the machining region (over the XY footprint in
   `input/geometry/machining-region.json`, leaving out surface within 0.3 mm of the original
   stock's faces) and for the rest of it; the lower of the two is the raw score.
   The reported reward is rounded to two decimals.
- The native project must contain at least one active operation with a calculated toolpath.

Preview the saved project's remaining stock with:

`python3 /media/user/data/agenthle/engineering/gcode/125162_319/software/preview_stock.py /media/user/data/agenthle/engineering/gcode/125162_319/output/machining.FCStd /home/user/cam-previews/attempt-1 --config /media/user/data/agenthle/engineering/gcode/125162_319/software/preview.json`

Use a new preview directory outside `output/` for each attempt. The result names a
remaining-stock STL that you can open in FreeCAD. The bundled FreeCAD voxel preview has
a known sloped-cut error; the provided preview replays the saved native toolpaths.

The evaluation runs this same replay on a separate machine with its own copies of the
inputs and the CAM runtime, on `output/machining.FCStd` alone; nothing else in `output/`
is read. A project the preview rejects (`invalid_delivery`) scores 0. That includes a
collision, a gouge or a rapid move through remaining material, changed job geometry,
unsupported mounting, a tool whose geometry differs from the original, a program the
LinuxCNC interpreter rejects, a project holding
objects whose Python classes come from outside FreeCAD's own workbenches, and a program
whose complete replay leaves some motion that cannot be proved safe. A rapid straight up
(+Z) from where a cutting move ended is proved clear when the shank, the holder and the
space above the cutter's top meet no remaining material along it; any other rapid must be
proved clear of all remaining material.

A feed move must use the original tool's spindle direction at positive RPM and
at most 0.2 cutter diameters per tooth unless the replay can prove the entire
cutter sweep clear of remaining stock. Otherwise the project scores 0. Feed per
tooth is mm/min divided by RPM and flute count (for mm/rev, divide by flute count
only). FreeCAD's internal feed values, including F in a Custom path, are in mm/s;
the LinuxCNC postprocessor converts standard feeds to mm/min. Clearance does not
waive the interpreter or collision checks.

The replay has time limits: 900 s to export the project, then 6300 s for the replay, of
which 120 s for the LinuxCNC interpreter, 5400 s for the safety check and 300 s for the stock
simulation. A step that runs out of time leaves the preview `unavailable`. The evaluation
allows every step at least half as long again (8100 s for the safety check, 600 s for the
stock simulation) to allow for runtime variation; a
replay that runs out of time in the evaluation is an evaluation error, not a score.

Toolpaths remain your responsibility. Optional OpenCAMLib adaptive sampling is
available through `/media/user/data/agenthle/engineering/gcode/125162_319/software/enable_adaptive.FCMacro` on a selected CAM Surface
operation; native standard sampling is also allowed. The script supplies no toolpath.

The saved operations must be executable through FreeCAD's LinuxCNC postprocessor
with the original tool geometry. Deliver the native project, including the
toolpaths; an STL alone is not a machining program. The operation sequence and
toolpath design are your choices.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
