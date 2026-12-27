You are designing a KiCad PCB layout for a Mini Encabulator.

## Input
- Schematic: `/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base/input/mini_encabulator.kicad_sch`
- KiCad launcher: `/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base/software/open_kicad.sh` (opens a schematic in the schematic editor, a board in the PCB editor, and a project, or nothing, in the KiCad project manager)

## Your Task
1. Open the schematic in KiCad and create a PCB layout from it.
2. Import all assigned footprints from the schematic.
3. Place all components for a compact board sized for an SN25 Polycase enclosure.
4. Add exactly four M3 mounting holes on a 1.575 inch by 1.26 inch rectangular spacing pattern.
5. Draw the board outline on `Edge.Cuts`.
6. Route all electrical connections.
7. Add GND copper zones on both `F.Cu` and `B.Cu`, fill them, and add ground stitching vias.
8. Run KiCad DRC and resolve all errors and unconnected items.

## Requirements in numbers
- Enclosure: the SN-25's base holds the board inside a wall that measures 64.7 mm × 45.1 mm at its floor, with the four mounting bosses on the 1.575 in × 1.26 in pattern centred inside it. The board outline must be closed and lie inside the 64.7 mm × 45.1 mm rectangle centred on the hole pattern, its 64.7 mm side along the 1.575 in spacing; the four holes must lie wholly inside the outline.
- Mounting holes: exactly four round holes of 3.2–3.4 mm diameter whose centres form a 40.005 mm × 32.004 mm rectangle (sides within 0.13 mm, diagonals within 0.19 mm).
- Ground: GND copper zones on both `F.Cu` and `B.Cu`, filled in the saved board, with each layer's GND zone outlines covering at least 80 % of the board area. At least two GND vias must each span `F.Cu` to `B.Cu` and reach a refilled GND zone on each of those layers. Direct contact and a continuous path through same-layer GND copper both count; neither path may depend on another via or a change of layer.
- Design rules: KiCad 10.0.8's defaults for a new project (the rules the schematic's own project gets) with the board minimum clearance set to 0.2 mm: minimum clearance 0.2 mm, which local clearance settings on zones, footprints or pads cannot go below; clearance 0.2 mm, track width 0.2 mm and vias of 0.6 mm with a 0.3 mm drill in the Default net class; minimum track width 0.2 mm, via diameter 0.5 mm, via annular ring 0.1 mm and through-hole 0.3 mm; copper-to-hole clearance 0.25 mm, hole-to-hole 0.25 mm and copper-to-board-edge clearance 0.5 mm; KiCad's default severities. Your board is checked with these rules whatever rules or exclusions you set in your own project.
- DRC is run on your saved board with this machine's KiCad, with the zones refilled and the board compared with the schematic: every footprint the schematic assigns must be on the board, once, with the schematic's footprint (library and name) and nets; values, attributes such as DNP and extra board-only footprints are not compared. Errors, unconnected items and those parity findings count; warnings do not.

## Output
Save the final board layout as:
`/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base/output/mini_encabulator.kicad_pcb`

## Environment
KiCad 10.0.8 is installed (`kicad`, `eeschema`, `pcbnew` and `kicad-cli`) with KiCad's standard symbol and footprint libraries. KiCad's Python scripting module `pcbnew` runs under `/usr/bin/python3` (Python 3.10, with NumPy and SciPy); the default `python3` is Python 3.12 and has no `pcbnew`. The Freerouting autorouter is in `/opt/freerouting` (`freerouting-1.9.0.jar` and `freerouting-2.1.0.jar`, run with `java -jar`; Java 21). PyMuPDF, pypdf and poppler's `pdftotext` read PDFs. The machine has 4 CPUs, 15 GB of memory and no network.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
