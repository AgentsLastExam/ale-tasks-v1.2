You are repairing a KiCad project for the SparkFun Qwiic Navigation Switch board.

## Input
- Broken KiCad project: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/input/project/SparkFun_Qwiic_Navigation.kicad_pro`
- Project files and local libraries: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/input/project`
- Datasheets: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/input/datasheets`
- KiCad launcher: `/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/software/open_kicad.sh` (opens the project in KiCad)

## Your Task
1. Open the project in the KiCad desktop UI.
2. Inspect U4 (`PCA9554`) and the project-local symbol/footprint libraries.
3. Restore U4's schematic Footprint field to the correct project-local footprint.
4. Update the PCB from the schematic so U4 is restored to the board. The repaired PCB must reference U4's footprint using the full library-qualified name (`library:footprint`) consistent with the project's `fp-lib-table`.
5. Save the repaired KiCad project and leave it release-ready.
6. Do not change circuit intent, non-target component values, non-target footprint assignments, unrelated nets, board outline, connectors, or mounting holes.
7. Do not solve this by directly editing raw KiCad source text files.

Release-ready means:
- U4 sits where the copper it left behind puts it: the trace endpoints mark its pad centres (pad 8 connects only to ground copper), and every pad lies on copper of the net the schematic gives it.
- DRC reports no unconnected items, and ERC and DRC report nothing new: the only findings left are ones the input project already has and that U4's missing footprint does not cause.
- Every export below is generated from the repaired project.

ERC and DRC are run again on your saved project with this machine's KiCad, using the input project's settings; DRC refills the zones and checks the board against the schematic.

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
- `placements.csv`: KiCad's component placement file in CSV format

## Environment
KiCad 10.0.8 is installed (`kicad`, `eeschema`, `pcbnew` and `kicad-cli`) with KiCad's standard symbol and footprint libraries. KiCad's Python scripting module `pcbnew` runs under `/usr/bin/python3` (Python 3.10); the default `python3` is Python 3.12 and has no `pcbnew`. PyMuPDF, pypdf and poppler's `pdftotext` can read the datasheets. The machine has 4 CPUs, 15 GB of memory and no network.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
