You are repairing a KiCad project for the SparkFun Qwiic Navigation Switch board.

## Input
- Broken KiCad project: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/input/project/SparkFun_Qwiic_Navigation.kicad_pro`
- Project files and local libraries: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/input/project`
- Datasheets: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/input/datasheets`
- KiCad launcher: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/software/open_kicad.sh` (opens the project in KiCad)

## Your Task
You may use the KiCad desktop, scripting, the CLI or direct source edits. The saved project must work in KiCad; the same release and rule checks apply regardless of how you make the repair.

1. Inspect U4 (`PCA9554`) and the project-local symbol/footprint libraries.
2. Restore U4's schematic Footprint field to the correct project-local footprint.
3. Update the PCB to match the schematic so U4 is restored to the board. The repaired PCB must reference U4's footprint using the full library-qualified name (`library:footprint`) consistent with the project's `fp-lib-table`.
4. Save the repaired KiCad project and leave it release-ready.
5. Do not change circuit intent, non-target component values, non-target footprint assignments, unrelated nets, board outline, connectors, or mounting holes.

Release-ready means:
- U4 sits where the copper it left behind puts it: the trace endpoints mark its pad centres (pad 8 connects only to ground copper), and every pad lies on copper of the net the schematic gives it. Match the intended position within 0.01 mm per axis and orientation within 0.01°. Keep the other footprints in place, including their pad and drilled geometry.
- DRC reports no unconnected items, and ERC and DRC report nothing new: the only findings left are ones the input project already has and that U4's missing footprint does not cause.
- The project travels with its libraries: keep the three project files, both tables, symbol library and footprint directory together, either directly in `output/` or in a project subfolder there. Use project-relative library paths; both U4 and SW2 must resolve to compatible local parts and retain their schematic-to-board links.
- Every export below is generated from the final saved project. Refill and save the copper zones before plotting. All required Gerber layers and Excellon drills must align in **one** frame (page or drill/place origin). Keep KiCad's layer identification in the plots or Gerber job file. Avoid conflicting copies of the release files.

ERC and DRC are run again on your saved project with this machine's KiCad, using the input project's settings; DRC refills the zones and checks the board against the schematic. Deliver matching reports using those settings. Keep the input's rule severities, pin conflict checks and design minima in force; do not add exclusions. KiCad's default report severity selection is fine; declared error/warning filters and optional parity reporting are supported. The inherited design need not be violation-free.

## Required Deliverables
Save all deliverables under:
`/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/output`

Required files and directories:
- `SparkFun_Qwiic_Navigation.kicad_pro`
- `SparkFun_Qwiic_Navigation.kicad_sch`
- `SparkFun_Qwiic_Navigation.kicad_pcb`
- `fp-lib-table`
- `sym-lib-table`
- `nav_local_symbols.kicad_sym`
- `nav_local_footprints.pretty/`
- `erc.json`: KiCad's ERC report in JSON
- `drc.json`: KiCad's DRC report in JSON
- `project.net`: a KiCad netlist (KiCad's s-expression or XML format)
- `gerbers/`: Gerber files with at least front and back copper, front and back solder mask, front and back silkscreen, and the board outline (Edge.Cuts)
- `drill/`: Excellon drill files, merged or split into plated and non-plated holes
- `board.xml`: the board in IPC-2581 format
- `board.d356`: the board's IPC-D-356 netlist
- `placements.csv`: KiCad's placement CSV for both sides, with correct references, values, packages, rotations and positions. Include all fitted surface-mount parts, including parts with locating holes or cutouts. Through-hole headers, etched jumpers, fiducials, standoffs and artwork may be omitted. Use one KiCad placement convention throughout (mm or inches, page or drill/place origin, optional negated bottom X). The IPC files must cover the board's electrical components and numbered pads. These exports may use their own consistent KiCad coordinate conventions.

The three project files, all six named release files and both nonempty fabrication directories are prerequisites for any credit, as are U4's qualified links, correct placement and connection, no opens and no U4 short or clearance violation. Library portability, preservation of the rest of the design, rule checks and export correctness are scored separately once those prerequisites are met.

## Environment
KiCad 10.0.8 is installed (`kicad`, `eeschema`, `pcbnew` and `kicad-cli`) with KiCad's standard symbol and footprint libraries. KiCad's Python scripting module `pcbnew` runs under `/usr/bin/python3` (Python 3.10); the default `python3` is Python 3.12 and has no `pcbnew`. PyMuPDF, pypdf and poppler's `pdftotext` can read the datasheets. The machine has 4 CPUs, 15 GB of memory and no network.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
