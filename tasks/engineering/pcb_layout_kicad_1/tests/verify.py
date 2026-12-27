"""Score the Mini Encabulator board: v1.1's 1.0 / 0.5 / 0 on measured facts.

The verifier runs in a separate sandbox of the solver's image, so its KiCad 10.0.8 is the agent's
build and root-owned. It reads output/mini_encabulator.kicad_pcb, or else (as v1.1 did) the first
other *.kicad_pcb directly in output/, only as a regular file (lstat on every path component: a link
counts as missing), and copies it into a private directory beside its own copy of the input
schematic and its own project file (assets/: KiCad 10.0.8's defaults for a new project, the rules
the supplied schematic's project gets, with the board minimum clearance set to 0.2 mm). Nothing the
agent saves beside the board, a project file, custom rules or DRC exclusions, is read.

DRC (fails score 0): kicad-cli pcb drc --refill-zones --schematic-parity --severity-all against that
schematic. Counted: violations of severity "error", unconnected items, and the parity findings the
instruction names, whatever their KiCad severity: missing and duplicate footprints and net
conflicts (KiCad's own findings), and a footprint whose library ID differs from the one the
schematic assigns to its reference (from pcbnew and the schematic's netlist). Values, attributes
such as DNP and footprints not in the schematic are not counted. A local clearance setting on a
zone, footprint or pad below the 0.2 mm minimum also fails (the instruction says they cannot go
below it). Warnings do not count.

Structure (fails score 0.5 when DRC passes), measured with pcbnew:
  - Edge.Cuts forms a closed outline;
  - exactly four round holes of 3.2-3.4 mm whose centres form a 40.005 x 32.004 mm rectangle
    (1.575 x 1.26 in): sides within 0.13 mm, diagonals within 0.19 mm;
  - the outline lies inside the 64.7 x 45.1 mm rectangle centred on the hole pattern, its long
    side along the pattern's 40.005 mm side: the inside of the SN-25 base at its floor (2.550 x
    1.778 in, Polycase drawing SN-25-01), whose bosses sit centred in it; each hole lies wholly
    inside the outline;
  - in the saved board every GND zone on F.Cu and B.Cu is filled, with a non-zero fill on each
    layer, and each layer's GND zone outlines cover at least 80 % of the board area;
  - after a refill, at least two through vias on GND, each reaching GND fill on F.Cu and B.Cu
    directly or through same-layer GND copper, without relying on another via.
v1.1 required a text match for Edge.Cuts, any four "MountingHole" footprints spanning the pattern,
any filled GND zone per layer, any two vias and 20 track segments; DRC ran on the bare board with
KiCad's built-in rules and no refill or parity.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
PROBE = HERE / "board_probe.py"
KICAD_PYTHON = "/usr/bin/python3"
OUTPUT = Path("/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base/output")
EXPECTED = "mini_encabulator.kicad_pcb"
NAME = "mini_encabulator"
MAX_BYTES = 200_000_000

SPAN_LONG, SPAN_SHORT = 1.575 * 25.4, 1.26 * 25.4
SIDE_TOL, DIAG_TOL = 0.13, 0.19
HOLE_MIN, HOLE_MAX = 3.2, 3.4
ENVELOPE_LONG, ENVELOPE_SHORT = 64.7, 45.1
MIN_GND_VIAS = 2
MIN_COVER = 0.80
MIN_CLEARANCE = 0.2
COUNTED_PARITY = {"missing_footprint", "duplicate_footprints", "net_conflict"}


class VerifierError(Exception):
    """Something wrong with the verifier or its reference data, never with the agent's board."""


def _plain_file(path: Path) -> bool:
    try:
        rel = path.relative_to(OUTPUT)
        current = OUTPUT
        if not stat.S_ISDIR(os.lstat(current).st_mode):
            return False
        for index, part in enumerate(rel.parts):
            current = current / part
            mode = os.lstat(current).st_mode
            if index == len(rel.parts) - 1:
                return stat.S_ISREG(mode) and os.lstat(current).st_size <= MAX_BYTES
            if not stat.S_ISDIR(mode):
                return False
    except (OSError, ValueError):
        return False
    return False


def find_board() -> tuple[Path | None, bool]:
    """(board, whether it has the instructed name); v1.1 took the first *.kicad_pcb in output/
    when the instructed one was missing."""
    if _plain_file(OUTPUT / EXPECTED):
        return OUTPUT / EXPECTED, True
    try:
        names = sorted(os.listdir(OUTPUT), key=str.lower)
    except OSError:
        return None, False
    for name in names:
        if name.lower().endswith(".kicad_pcb") and _plain_file(OUTPUT / name):
            return OUTPUT / name, False
    return None, False


def kicad_env(home: Path) -> dict:
    config = home / ".config" / "kicad" / "10.0"
    config.mkdir(parents=True, exist_ok=True)
    for table in ("sym-lib-table", "fp-lib-table"):
        shutil.copyfile(f"/usr/share/kicad/template/{table}", config / table)
    (config / "kicad_advanced").write_text(f"MaximumThreads={max(1, min(os.cpu_count() or 1, 4))}\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KICAD", "PYTHON"))}
    env.update({"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "LANG": "C.UTF-8",
                "LC_ALL": "C.UTF-8"})
    env.pop("DISPLAY", None)
    return env


def run(cmd: list[str], cwd: Path, env: dict, timeout: int = 900) -> bool:
    try:
        done = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def schematic_footprints(work: Path, env: dict) -> dict:
    """{reference: footprint} for every symbol of the verifier's schematic that assigns one."""
    import xml.etree.ElementTree as ET

    d = work / "schematic"
    d.mkdir()
    shutil.copyfile(ASSETS / f"{NAME}.kicad_sch", d / f"{NAME}.kicad_sch")
    shutil.copyfile(ASSETS / f"{NAME}.kicad_pro", d / f"{NAME}.kicad_pro")
    if not run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", "net.xml", f"{NAME}.kicad_sch"],
               d, env):
        raise VerifierError("kicad-cli could not export the verifier's own schematic")
    root = ET.parse(d / "net.xml").getroot()
    found = {c.get("ref"): (c.findtext("footprint") or "") for block in root.findall("components")
             for c in block.findall("comp")}
    if len(found) != 17:
        raise VerifierError(f"the verifier's schematic lists {len(found)} footprints, not 17")
    return {ref: fp for ref, fp in found.items() if fp}


def private_project(work: Path, name: str, board: bytes) -> Path:
    d = work / name
    d.mkdir()
    (d / f"{NAME}.kicad_pcb").write_bytes(board)
    shutil.copyfile(ASSETS / f"{NAME}.kicad_sch", d / f"{NAME}.kicad_sch")
    shutil.copyfile(ASSETS / f"{NAME}.kicad_pro", d / f"{NAME}.kicad_pro")
    return d


def drc_facts(report: dict, probe: dict, sch_footprints: dict) -> dict:
    errors = [v for v in report.get("violations", []) or [] if v.get("severity") == "error"]
    unconnected = report.get("unconnected_items", []) or []
    parity = [p for p in report.get("schematic_parity", []) or [] if p.get("type") in COUNTED_PARITY]
    board = {}
    for fp in probe["footprints"]:
        board.setdefault(fp["ref"], []).append(fp["fpid"])
    wrong_id = sorted(f"{ref}: {fpid} where the schematic assigns {want}" for ref, want in sch_footprints.items()
                      for fpid in board.get(ref, []) if fpid != want)
    low = [f"{what}: {value:g} mm" for what, value in probe.get("clearance_overrides", [])
           if value < MIN_CLEARANCE - 1e-9]

    def summary(items):
        return [f"{i.get('type')}: {i.get('description')} "
                f"({'; '.join(str(x.get('description')) for x in i.get('items', []) or [])})" for i in items[:15]]

    return {"errors": len(errors), "unconnected": len(unconnected), "parity": len(parity),
            "footprint_id_mismatches": wrong_id[:15], "clearance_below_minimum": low[:15],
            "error_items": summary(errors), "unconnected_items": summary(unconnected),
            "parity_items": summary(parity),
            "passes": not errors and not unconnected and not parity and not wrong_id and not low}


def _rectangle(points: list[tuple[float, float]]) -> tuple[bool, list[float]]:
    d = sorted(math.dist(a, b) for i, a in enumerate(points) for b in points[i + 1:])
    diagonal = math.hypot(SPAN_LONG, SPAN_SHORT)
    ok = (all(abs(x - SPAN_SHORT) <= SIDE_TOL for x in d[0:2]) and all(abs(x - SPAN_LONG) <= SIDE_TOL for x in d[2:4])
          and all(abs(x - diagonal) <= DIAG_TOL for x in d[4:6]))
    return ok, [round(x, 4) for x in d]


def _inside(point, polygon) -> bool:
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _edge_distance(point, polygon) -> float:
    best = math.inf
    px, py = point
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:] + polygon[:1]):
        dx, dy = x2 - x1, y2 - y1
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(px - (x1 + t * dx), py - (y1 + t * dy)))
    return best


def structure(probe: dict) -> dict:
    checks: dict = {}
    facts: dict = {}
    outlines = [o for o in probe.get("outlines", []) if len(o) >= 3]
    checks["outline_closed"] = bool(probe.get("outline_closed")) and bool(outlines)

    holes = [h for h in probe["holes"] if h["round"] and HOLE_MIN - 1e-6 <= h["drill"] <= HOLE_MAX + 1e-6]
    facts["mounting_holes"] = [[h["ref"], round(h["x"], 4), round(h["y"], 4), round(h["drill"], 4)] for h in holes]
    centres = [(h["x"], h["y"]) for h in holes]
    pattern = len(holes) == 4
    if pattern:
        pattern, facts["hole_distances_mm"] = _rectangle(centres)
    checks["four_m3_holes_on_pattern"] = pattern

    fits = False
    if pattern and checks["outline_closed"]:
        # The pattern's long side gives the enclosure's long axis; its centre is the enclosure's.
        pairs = sorted(((math.dist(a, b), a, b) for i, a in enumerate(centres) for b in centres[i + 1:]))
        _, a, b = pairs[2]
        ux, uy = (b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)
        cx, cy = sum(x for x, _ in centres) / 4, sum(y for _, y in centres) / 4
        points = [p for o in outlines for p in o]
        along = [(x - cx) * ux + (y - cy) * uy for x, y in points]
        across = [-(x - cx) * uy + (y - cy) * ux for x, y in points]
        reach = (max(abs(v) for v in along), max(abs(v) for v in across))
        facts["outline_reach_from_pattern_centre_mm"] = [round(reach[0], 4), round(reach[1], 4)]
        facts["outline_extent_mm"] = [round(max(along) - min(along), 4), round(max(across) - min(across), 4)]
        inside = all(any(_inside(c, o) and _edge_distance(c, o) >= h["drill"] / 2 for o in outlines)
                     for c, h in zip(centres, holes))
        facts["holes_inside_outline"] = inside
        fits = reach[0] <= ENVELOPE_LONG / 2 + 1e-6 and reach[1] <= ENVELOPE_SHORT / 2 + 1e-6 and inside
    checks["fits_sn25"] = fits

    gnd = [i for i, z in enumerate(probe["zones"]) if z["net"] == "GND"]
    area = {layer: sum(probe["zones"][i]["filled_area_mm2"].get(layer, 0.0) for i in gnd) for layer in ("F.Cu", "B.Cu")}
    facts["gnd_fill_after_refill_mm2"] = {k: round(v, 2) for k, v in area.items()}
    saved = probe["saved_zones"]["layers"]
    facts["saved_gnd_zones"] = {k: {"fill_mm2": round(v["saved_fill_mm2"], 2), "unfilled_zones": v["unfilled_zones"],
                                    "outline_cover": round(v["outline_cover"], 4)} for k, v in saved.items()}
    checks["gnd_filled_both_layers"] = all(saved[k]["saved_fill_mm2"] > 0 and not saved[k]["unfilled_zones"]
                                           for k in ("F.Cu", "B.Cu"))
    checks["gnd_zones_cover_board"] = all(saved[k]["outline_cover"] >= MIN_COVER for k in ("F.Cu", "B.Cu"))

    contacts = [via["gnd_contacts"] for via in probe["vias"] if via["net"] == "GND" and via["through"]]
    stitching = [contact for contact in contacts if "F.Cu" in contact and "B.Cu" in contact]
    facts["gnd_stitching_vias"] = len(stitching)
    facts["gnd_stitches_using_routed_copper"] = sum("routed" in contact.values() for contact in stitching)
    facts["gnd_through_vias_missing_fill_path"] = {
        layer: sum(layer not in contact for contact in contacts) for layer in ("F.Cu", "B.Cu")
    }
    checks["gnd_stitching_vias"] = len(stitching) >= MIN_GND_VIAS
    return {"checks": checks, "facts": facts, "passes": all(checks.values())}


def score_board(drc: dict, probe: dict, sch_footprints: dict) -> dict:
    result = {"drc": drc_facts(drc, probe, sch_footprints), "reward": 0.0}
    if not result["drc"]["passes"]:
        result["reason"] = "DRC errors, unconnected items, footprint or net parity findings, or clearance below 0.2 mm"
        return result
    result["structure"] = structure(probe)
    result["reward"] = 1.0 if result["structure"]["passes"] else 0.5
    result["reason"] = "DRC and structure pass" if result["reward"] == 1.0 else "DRC passes, structure fails"
    return result


def verify() -> dict:
    result: dict = {"reward": 0.0}
    board_path, named = find_board()
    result["board"] = board_path.name if board_path else None
    result["board_has_instructed_name"] = named
    with tempfile.TemporaryDirectory(prefix="pcb-verify-") as tmp:
        work = Path(tmp)
        env = kicad_env(work / "home")
        if board_path is None:
            result["reason"] = "no .kicad_pcb in output/"
            return result
        try:
            data = board_path.read_bytes()
        except OSError:
            result["reason"] = "the board cannot be read"
            return result
        d = private_project(work, "delivered", data)
        report = d / "verifier-drc.json"
        drc_ran = run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones",
                       "--schematic-parity", "-o", str(report), f"{NAME}.kicad_pcb"], d, env)
        drc = load_json(report) if drc_ran else None
        if not isinstance(drc, dict):
            result["reason"] = "KiCad could not run DRC on the board"
            return result
        if not run([KICAD_PYTHON, "-I", "-c", "import pcbnew"], work, env, timeout=120):
            raise VerifierError("KiCad's Python module does not import")
        sch_footprints = schematic_footprints(work, env)
        p = private_project(work, "probe", data)
        out = work / "probe.json"
        run([KICAD_PYTHON, "-I", str(PROBE), str(p / f"{NAME}.kicad_pcb"), str(out)], work, env)
        probe = load_json(out)
        if not isinstance(probe, dict) or (not probe.get("ok") and probe.get("stage") != "load"):
            raise VerifierError(f"the board probe failed: {(probe or {}).get('error')}")
        if not probe.get("ok"):
            result["reason"] = f"pcbnew could not load the board: {probe.get('error')}"
            return result
        result.update(score_board(drc, probe, sch_footprints))
    return result


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
