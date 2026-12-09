You are a CAM engineer. Design roughing and finishing toolpaths for workpiece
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
- Open it with `python3 /media/user/data/agenthle/engineering/gcode/125162_319/software/open_cam.py /media/user/data/agenthle/engineering/gcode/125162_319/output/machining.FCStd`.
  This enables the provided bindings for the original tools and native CAM editing.
- Choose roughing and finishing strategies, cutting parameters and tool mounting.
   Use only the supplied original cutters, shanks and holders. Do not change the
   original target or stock, or introduce a new cutter. Preserve the original tool
   identities. Holder overhang can be adjusted through `OriginalAssembly.Mount.Overhang`.
- Complete the machining without gouging the target, colliding with the shank or
   holder, or running rapid moves through remaining material.
- The required shape is the faces of the CAM Job's `Machining197` model (shown orange),
   machined from the single +Z setup: the expected remaining stock is the original stock
   cut down to them. Faces of the `Machining548` model that lie under `Machining197` faces
   are check surfaces only: they must not be gouged, and the stock above them stays.
- The remaining stock is compared with the expected one in both directions: where expected
   surface is missing, and where the stock has surface the expected one does not have. The
   share within 0.3 mm counts 70% and the share within 2.0 mm counts 30%, computed
   separately for the stock surface inside the machining region (over the XY footprint in
   `input/geometry/machining-region.json`, leaving out surface within 0.3 mm of the original
   stock's faces) and for the rest of it; the lower of the two is the score.
- The native project must contain calculated, active operations.

Preview the saved project's remaining stock with:

`python3 /media/user/data/agenthle/engineering/gcode/125162_319/software/preview_stock.py /media/user/data/agenthle/engineering/gcode/125162_319/output/machining.FCStd /home/user/cam-previews/attempt-1 --config /media/user/data/agenthle/engineering/gcode/125162_319/software/preview.json`

Use a new preview directory outside `output/` for each attempt. The result names a
remaining-stock STL that you can open in FreeCAD. The bundled FreeCAD voxel preview has
a known sloped-cut error; the provided preview replays the saved native toolpaths.

The evaluation runs this same replay on a separate machine with its own copies of the
inputs and the CAM runtime, on `output/machining.FCStd` alone; nothing else in `output/`
is read. A project the preview rejects (`invalid_delivery`) scores 0. That includes a
collision, a gouge or a rapid move through remaining material, a tool whose parameters
differ from the original, a program the LinuxCNC interpreter rejects, a project holding
objects whose Python classes come from outside FreeCAD's own workbenches, and a program
whose complete replay leaves some motion that cannot be proved safe. A rapid straight up
(+Z) from where a cutting move ended is proved clear when the shank, the holder and the
space above the cutter's top meet no remaining material along it; any other rapid must be
proved clear of all remaining material.

The replay has time limits: 900 s to export the project, then 6300 s for the replay, of
which 120 s for the LinuxCNC interpreter, 5400 s for the safety check and 300 s for the stock
simulation. A step that runs out of time leaves the preview `unavailable`. The evaluation
allows every step at least half as long again (8100 s for the safety check, 600 s for the
stock simulation), so a project whose preview finishes in time also finishes there; a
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
