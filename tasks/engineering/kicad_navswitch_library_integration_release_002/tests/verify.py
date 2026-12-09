"""Score the repaired KiCad navswitch project and its release package.

The verifier runs in a separate sandbox of the solver's image, so its KiCad 10.0.8 is the agent's
build and root-owned. It reads only the declared output tree and only regular files (lstat on every
path component: a link anywhere on the path counts as missing), copies what it reads into a private
directory, and runs KiCad there with its own project file and libraries (assets/gold, which equal
the input's), so nothing the agent saves can change a rule, a severity, an exclusion or a library.
ERC and DRC are run here; the agent's erc.json and drc.json only have to be KiCad's reports on the
delivered files. The baselines are the gold project's ERC and DRC in this same build, computed on
every run.

Gates (any failure scores 0), v1.1's plus one:
  - the deliverables v1.1 required: the project, schematic and board, erc.json, drc.json,
    project.net, board.xml, board.d356, placements.csv, and non-empty gerbers/ and drill/;
  - U4's schematic Footprint field is nav_local_footprints:PCA9554_PW_local (read from the netlist
    kicad-cli exports from the delivered schematic);
  - the board has U4 with that footprint;
  - new: U4 sits where the surviving copper puts it: on B.Cu at (147.955, 104.775) mm within
    0.01 mm and rotated 180 degrees within 0.01 degree (the input's track ends meet 15 of its pad
    centres there on their own nets, pad 8 meets only the ground zone, and pad 1 only meets the
    ADR0 track at 180); each of its 16 pads is on the net the gold board gives it and touches
    copper of that net after the zones are refilled; DRC (refilled zones) reports no unconnected
    items and no short, crossing or clearance violation naming U4.
Components, v1.1's weights on the 0.15 base:
  - 0.05 nav_local_footprints.pretty/PCA9554_PW_local.kicad_mod delivered;
  - 0.10 every other symbol's Footprint field and value equal the gold schematic's;
  - 0.10 the board's reference set equals the gold board's; every footprint but U4 keeps the input
    board's side, position (0.01 mm) and rotation (0.01 degree); the Edge.Cuts drawings equal the
    input's (0.01 mm); the board's net names equal the gold board's;
  - 0.20 project.net (KiCad's s-expression or XML netlist) is the repaired design's: its pin-to-net
    map equals the gold schematic's (repairing a footprint field changes no connection), U4's
    footprint is nav_local_footprints:PCA9554_PW_local and every component's footprint equals the
    delivered schematic's;
  - 0.10 erc.json is KiCad's JSON ERC report on the delivered schematic (by its "source"; counts
    are not compared) and the verifier's ERC finds no more findings of any (severity, type) than
    in the gold project;
  - 0.10 drc.json is KiCad's JSON DRC report on the delivered board, and the verifier's DRC with
    --refill-zones and --schematic-parity finds no unconnected items, no more violations of any
    (severity, type) than the gold board, and no parity finding other than a field mismatch
    beyond the gold board's;
  - 0.10 gerbers/ holds, by Gerber X2 FileFunction (or the .gbrjob), front and back copper,
    solder mask and silkscreen and the board profile, and both the back copper and the back
    solder mask have a pad at each of U4's 16 pad centres (page or drill/place origin, 0.01 mm);
  - 0.05 drill/ holds Excellon files, merged or split into PTH and NPTH, drilling as many holes
    as the board has;
  - 0.05 placements.csv has U4 on the bottom at its board position (mm or inches, page or
    drill/place origin, either axis sign); board.xml is IPC-2581 with U4 on the bottom copper and
    its 16 pads there at their board positions; board.d356 is IPC-D-356 with bottom-side (A02)
    test records at U4's 16 pad positions (page or drill/place origin, either Y direction).
"""

from __future__ import annotations

import collections
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from orbit_verify import write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fabcheck  # noqa: E402
from fabcheck import FabError  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base/output")
GOLD = HERE / "assets" / "gold"
INPUT_BOARD = HERE / "assets" / "input" / "SparkFun_Qwiic_Navigation.kicad_pcb"
PROBE = HERE / "board_probe.py"
KICAD_PYTHON = "/usr/bin/python3"

B = "SparkFun_Qwiic_Navigation"
TARGET = "U4"
U4_FOOTPRINT = "nav_local_footprints:PCA9554_PW_local"
U4_POSE = (147.955, 104.775, 180.0)
POS_TOL = 0.01
ROT_TOL = 0.01
MAX_BYTES = 200_000_000
PROJECT_FILES = [f"{B}.kicad_pro", f"{B}.kicad_sch", f"{B}.kicad_pcb", "fp-lib-table", "sym-lib-table",
                 "nav_local_symbols.kicad_sym"]
REQUIRED_FILES = ["erc.json", "drc.json", "project.net", "board.xml", "board.d356", "placements.csv"]
REQUIRED_DIRS = ["gerbers", "drill"]
SUPPORT = ["fp-lib-table", "sym-lib-table", "nav_local_symbols.kicad_sym", "nav_local_footprints.pretty"]
SHORT_TYPES = {"shorting_items", "tracks_crossing", "clearance", "hole_clearance", "copper_edge_clearance"}
FIELD_PARITY = {"footprint_symbol_field_mismatch"}
WEIGHTS = {
    "local_footprint_file": 0.05,
    "non_target_schematic_footprints_values": 0.10,
    "pcb_preserved": 0.10,
    "netlist_matches_repair": 0.20,
    "erc_no_new_findings": 0.10,
    "drc_clean_against_baseline": 0.10,
    "gerbers": 0.10,
    "drill": 0.05,
    "placements_ipc": 0.05,
}
BASE = 0.15


class VerifierError(Exception):
    """Something wrong with the verifier or its reference data, never with the agent's files."""


# ---- reading the output tree -------------------------------------------------------------------

def _plain(path: Path, want_dir: bool) -> bool:
    """True when every component from OUTPUT down is a real directory and the last one is a
    regular file (or directory): links are never followed."""
    try:
        rel = path.relative_to(OUTPUT)
    except ValueError:
        return False
    current = OUTPUT
    try:
        if not stat.S_ISDIR(os.lstat(current).st_mode):
            return False
        for index, part in enumerate(rel.parts):
            current = current / part
            mode = os.lstat(current).st_mode
            last = index == len(rel.parts) - 1
            if last:
                return stat.S_ISDIR(mode) if want_dir else stat.S_ISREG(mode)
            if not stat.S_ISDIR(mode):
                return False
    except OSError:
        return False
    return want_dir and not rel.parts


def _walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        yield Path(dirpath), dirnames, filenames


def find(name: str, want_dir: bool = False) -> Path | None:
    """v1.1's lookup, inside the output tree only: output/<name>, output/project/<name>, else the
    shallowest match anywhere below output/."""
    for candidate in (OUTPUT / name, OUTPUT / "project" / name):
        if _plain(candidate, want_dir):
            return candidate
    matches = []
    if _plain(OUTPUT, True):
        for dirpath, dirnames, filenames in _walk(OUTPUT):
            for entry in (dirnames if want_dir else filenames):
                if entry == name and _plain(dirpath / entry, want_dir):
                    matches.append(dirpath / entry)
    if not matches:
        return None
    return min(matches, key=lambda p: (len(p.parts), str(p).lower()))


def read(path: Path | None) -> bytes | None:
    if path is None or not _plain(path, False):
        return None
    try:
        if os.lstat(path).st_size > MAX_BYTES:
            return None
        with open(path, "rb") as handle:
            return handle.read(MAX_BYTES + 1)
    except OSError:
        return None


def dir_files(directory: Path | None) -> list[Path]:
    """Regular files directly in a delivered directory, by name."""
    if directory is None or not _plain(directory, True):
        return []
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return []
    return [directory / n for n in names if _plain(directory / n, False)]


# ---- running KiCad ------------------------------------------------------------------------------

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


def project_dir(work: Path, name: str, sch: bytes, pcb: bytes) -> Path:
    """A private project: the given schematic and board with the verifier's project file and
    libraries."""
    d = work / name
    d.mkdir()
    for item in SUPPORT + [f"{B}.kicad_pro"]:
        src = GOLD / item
        (shutil.copytree if src.is_dir() else shutil.copyfile)(src, d / item)
    (d / f"{B}.kicad_sch").write_bytes(sch)
    (d / f"{B}.kicad_pcb").write_bytes(pcb)
    return d


def kicad_facts(d: Path, env: dict) -> dict:
    """ERC, DRC (refilled, with parity), the schematic's netlist and the board probe for one
    private project; a part that fails is None."""
    facts = {}
    erc = d / "verifier-erc.json"
    facts["erc"] = load_json(erc) if run(["kicad-cli", "sch", "erc", "--format", "json", "--severity-all",
                                          "-o", str(erc), f"{B}.kicad_sch"], d, env) else None
    net = d / "verifier-net.xml"
    facts["netlist"] = None
    if run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", str(net), f"{B}.kicad_sch"],
           d, env):
        try:
            facts["netlist"] = fabcheck.read_netlist(net.read_bytes())
            facts["sch_footprints"] = sch_footprints(net.read_bytes())
        except FabError:
            facts["netlist"] = None
    # The probe and DRC work on copies, so neither sees the other's refilled zones.
    probe_dir = d / "probe"
    probe_dir.mkdir()
    for item in SUPPORT + [f"{B}.kicad_pro", f"{B}.kicad_pcb"]:
        src = d / item
        (shutil.copytree if src.is_dir() else shutil.copyfile)(src, probe_dir / item)
    out = d / "verifier-probe.json"
    run([KICAD_PYTHON, "-I", str(PROBE), str(probe_dir / f"{B}.kicad_pcb"), str(out)], d, env)
    probe = load_json(out)
    if not isinstance(probe, dict) or (not probe.get("ok") and probe.get("stage") != "load"):
        raise VerifierError(f"the board probe failed: {(probe or {}).get('error')}")
    facts["probe"] = probe if probe.get("ok") else None
    drc = d / "verifier-drc.json"
    facts["drc"] = load_json(drc) if run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-all",
                                          "--refill-zones", "--schematic-parity", "-o", str(drc),
                                          f"{B}.kicad_pcb"], d, env) else None
    return facts


def sch_footprints(xml: bytes) -> dict:
    import xml.etree.ElementTree as ET

    root = ET.fromstring(xml)
    return {c.get("ref"): (c.findtext("footprint") or "") for c in root.iter("comp")}


def histogram(report: dict, kind: str) -> collections.Counter:
    items = []
    if kind == "erc":
        for sheet in report.get("sheets", []) or []:
            items.extend(sheet.get("violations", []) or [])
    else:
        items = report.get(kind, []) or []
    return collections.Counter((str(i.get("severity")), str(i.get("type"))) for i in items if isinstance(i, dict))


def beyond(found: collections.Counter, baseline: collections.Counter) -> dict:
    return {f"{sev}/{typ}": n - baseline.get((sev, typ), 0) for (sev, typ), n in sorted(found.items())
            if n > baseline.get((sev, typ), 0)}


# ---- scoring ---------------------------------------------------------------------------------------

def rot_diff(a: float, b: float) -> float:
    d = (a - b) % 360.0
    return min(d, 360.0 - d)


def by_ref(probe: dict) -> dict:
    return {f["ref"]: f for f in probe["footprints"]}


def u4_gate(probe: dict, gold_probe: dict, drc: dict | None, details: dict) -> bool:
    u4 = by_ref(probe).get(TARGET)
    gold_u4 = by_ref(gold_probe)[TARGET]
    expected = {p["number"]: p["net"] for p in gold_u4["pads"]}
    problems = []
    if u4 is None:
        problems.append("U4 is not on the board")
    else:
        if not u4["flipped"] or u4["layer"] != "B.Cu":
            problems.append(f"U4 is on {u4['layer']}, not B.Cu")
        if abs(u4["x"] - U4_POSE[0]) > POS_TOL or abs(u4["y"] - U4_POSE[1]) > POS_TOL:
            problems.append(f"U4 at ({u4['x']:.4f}, {u4['y']:.4f}) mm, not ({U4_POSE[0]}, {U4_POSE[1]})")
        if rot_diff(u4["rot"], U4_POSE[2]) > ROT_TOL:
            problems.append(f"U4 rotated {u4['rot']:.3f} degrees, not 180")
        pads = {p["number"]: p for p in u4["pads"]}
        if set(pads) != set(expected):
            problems.append(f"U4 pads {sorted(pads)} are not {sorted(expected)}")
        for number, net in sorted(expected.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
            pad = pads.get(number)
            if pad is None:
                continue
            if pad["net"] != net:
                problems.append(f"U4 pad {number} on net {pad['net']!r}, not {net!r}")
            elif pad["copper_links"] < 1:
                problems.append(f"U4 pad {number} touches no {net} copper")
    if drc is None:
        problems.append("DRC did not run on the delivered board")
    else:
        unconnected = len(drc.get("unconnected_items", []) or [])
        if unconnected:
            problems.append(f"DRC reports {unconnected} unconnected items")
        for v in drc.get("violations", []) or []:
            if v.get("type") in SHORT_TYPES and any(
                    re.search(r"\bU4\b", str(i.get("description", ""))) for i in v.get("items", []) or []):
                problems.append(f"DRC {v.get('type')}: {v.get('description')} "
                                f"({'; '.join(str(i.get('description')) for i in v.get('items', []))})")
    details["u4_problems"] = problems[:25]
    return not problems


def pcb_preserved(probe: dict, gold_probe: dict, input_probe: dict, details: dict) -> bool:
    problems = []
    refs, gold_refs = set(by_ref(probe)), set(by_ref(gold_probe))
    if refs != gold_refs:
        problems.append(f"references missing {sorted(gold_refs - refs)[:10]}, extra {sorted(refs - gold_refs)[:10]}")
    mine = by_ref(probe)
    for ref, fp in sorted(by_ref(input_probe).items()):
        got = mine.get(ref)
        if ref == TARGET or got is None:
            continue
        if (got["layer"] != fp["layer"] or abs(got["x"] - fp["x"]) > POS_TOL or abs(got["y"] - fp["y"]) > POS_TOL
                or rot_diff(got["rot"], fp["rot"]) > ROT_TOL):
            problems.append(f"{ref} moved: {got['layer']} ({got['x']:.3f}, {got['y']:.3f}) {got['rot']:.2f} "
                            f"instead of {fp['layer']} ({fp['x']:.3f}, {fp['y']:.3f}) {fp['rot']:.2f}")
    if not same_edges(probe["edges"], input_probe["edges"]):
        problems.append("Edge.Cuts drawings differ from the input board's")
    if set(probe["nets"]) != set(gold_probe["nets"]):
        problems.append(f"net names missing {sorted(set(gold_probe['nets']) - set(probe['nets']))[:10]}, "
                        f"extra {sorted(set(probe['nets']) - set(gold_probe['nets']))[:10]}")
    details["pcb_problems"] = problems[:25]
    return not problems


def _shape_points(shape: dict) -> list:
    points = [shape["start"], shape["end"]]
    if "mid" in shape:
        points.append(shape["mid"])
    points += shape.get("points", [])
    return points


def same_edges(a: list, b: list) -> bool:
    if len(a) != len(b):
        return False
    left = list(b)
    for shape in a:
        match = None
        for index, other in enumerate(left):
            pa, pb = _shape_points(shape), _shape_points(other)
            if shape["type"] != other["type"] or len(pa) != len(pb):
                continue
            direct = all(abs(x[0] - y[0]) <= POS_TOL and abs(x[1] - y[1]) <= POS_TOL for x, y in zip(pa, pb))
            swapped = len(pa) == 2 and all(abs(x[0] - y[0]) <= POS_TOL and abs(x[1] - y[1]) <= POS_TOL
                                           for x, y in zip(pa, reversed(pb)))
            if direct or swapped:
                match = index
                break
        if match is None:
            return False
        left.pop(match)
    return True


def gerbers_ok(files: list[Path], probe: dict, details: dict) -> bool:
    functions = {}
    texts = {}
    job = {}
    for path in files:
        data = read(path)
        if data is None:
            continue
        if path.suffix.lower() == ".gbrjob":
            job.update(fabcheck.gbrjob_functions(data))
            continue
        text = fabcheck.text_of(data)
        if "%FS" not in text:
            continue
        texts[path.name] = text
        functions[path.name] = fabcheck.gerber_function(text)
    layers = {}
    for name, text in texts.items():
        kind = fabcheck.classify_function(functions[name] or job.get(name))
        if kind:
            layers.setdefault(kind, []).append(name)
    required = ["copper_top", "copper_bottom", "mask_top", "mask_bottom", "silk_top", "silk_bottom", "outline"]
    missing = [k for k in required if k not in layers]
    details["gerber_layers"] = {k: v for k, v in sorted(layers.items())}
    if missing:
        details["gerber_problem"] = f"no Gerber for {missing}"
        return False
    for kind, what in (("copper_bottom", "pads"), ("mask_bottom", "mask openings")):
        if not any(_u4_in_gerber(texts[name], probe, details) for name in layers[kind]):
            details["gerber_problem"] = f"the {kind.replace('_', ' ')} Gerber lacks U4's 16 {what} at their board positions"
            return False
    return True


def _u4_in_gerber(text: str, probe: dict, details: dict) -> bool:
    """True when a Gerber flashes (or draws a region) at each of U4's 16 pad centres, plotted from
    the page or the drill/place origin."""
    try:
        flashes = fabcheck.gerber_pads(text)
    except FabError as error:
        details.setdefault("gerber_read_errors", []).append(str(error))
        return False
    u4 = by_ref(probe)[TARGET]
    for ox, oy in [(0.0, 0.0), tuple(probe["aux_origin"])]:
        found = sum(1 for pad in u4["pads"]
                    if any(abs(fx - (pad["x"] - ox)) <= POS_TOL and abs(fy + (pad["y"] - oy)) <= POS_TOL
                           for fx, fy in flashes))
        if found == len(u4["pads"]) == 16:
            return True
    return False


def drill_ok(files: list[Path], probe: dict, details: dict) -> bool:
    expected = len(probe["holes"]) + len(probe["vias"])
    counts = []
    for path in files:
        data = read(path)
        if data is None:
            continue
        try:
            hits, plating = fabcheck.excellon_hits(fabcheck.text_of(data))
        except FabError:
            continue
        counts.append((path.name, hits, plating))
    details["drill_files"] = [[n, h, p] for n, h, p in counts]
    details["board_holes"] = expected
    if not counts:
        details["drill_problem"] = "no Excellon file in drill/"
        return False
    totals = {h for _, h, _ in counts}
    totals.add(sum(h for _, h, _ in counts))
    totals.add(sum(h for _, h, p in counts if p in ("pth", "npth")))
    if expected in totals:
        return True
    details["drill_problem"] = f"Excellon files drill {sorted(totals)} holes, the board has {expected}"
    return False


def placements_ok(data: dict, probe: dict, details: dict) -> bool:
    u4 = by_ref(probe)[TARGET]
    problems = []
    try:
        rows = [r for r in fabcheck.placement_rows(data["placements.csv"]) if r.get("ref") == TARGET]
        if len(rows) != 1:
            problems.append(f"placements.csv has {len(rows)} rows for U4")
        else:
            row = rows[0]
            if row.get("side", "").lower() not in ("bottom", "bot", "b"):
                problems.append(f"placements.csv puts U4 on {row.get('side')!r}")
            try:
                px, py = float(row["posx"]), float(row["posy"])
            except ValueError:
                problems.append("placements.csv U4 position is not numeric")
            else:
                hit = False
                for scale in (1.0, 25.4):
                    for ox, oy in [(0.0, 0.0), tuple(probe["aux_origin"])]:
                        for sx in (1, -1):
                            for sy in (1, -1):
                                if (abs(px * scale - sx * (u4["x"] - ox)) <= POS_TOL
                                        and abs(py * scale - sy * (u4["y"] - oy)) <= POS_TOL):
                                    hit = True
                if not hit:
                    problems.append(f"placements.csv puts U4 at ({px}, {py}), not at its board position")
    except FabError as error:
        problems.append(str(error))
    u4_pads = {p["number"]: (p["x"], p["y"]) for p in u4["pads"]}
    try:
        ipc = fabcheck.ipc2581_pads(data["board.xml"], TARGET)
        if not ipc["side"]:
            problems.append("board.xml does not put U4 on the bottom copper layer")
        if not _pads_match(ipc["pads"], u4_pads, probe):
            problems.append("board.xml does not place U4's 16 pads on the bottom copper at their board positions")
    except FabError as error:
        problems.append(f"board.xml: {error}")
    try:
        d356 = fabcheck.d356_pads(data["board.d356"], TARGET)
        bottom = {pin: [(x, y) for access, x, y in recs if access == "02"] for pin, recs in d356.items()}
        if not _pads_match(bottom, u4_pads, probe):
            problems.append("board.d356 lacks bottom-side (A02) test records at U4's 16 pad positions")
    except FabError as error:
        problems.append(f"board.d356: {error}")
    details["placement_problems"] = problems
    return not problems


def _pads_match(found: dict, pads: dict, probe: dict) -> bool:
    """True when, for one origin (page or drill/place) and one Y direction, every one of U4's 16
    pads has a reported position within 0.01 mm of its board position."""
    if len(pads) != 16:
        return False
    for ox, oy in [(0.0, 0.0), tuple(probe["aux_origin"])]:
        for sy in (1, -1):
            if all(any(abs(fx - (x - ox)) <= POS_TOL and abs(fy - sy * (y - oy)) <= POS_TOL
                       for fx, fy in found.get(pin, ())) for pin, (x, y) in pads.items()):
                return True
    return False


def verify() -> dict:
    details: dict = {}
    checks: dict = {}
    result = {"reward": 0.0, "checks": checks, "details": details}

    paths = {name: find(name) for name in PROJECT_FILES + REQUIRED_FILES}
    data = {name: read(path) for name, path in paths.items()}
    dirs = {name: find(name, want_dir=True) for name in REQUIRED_DIRS + ["nav_local_footprints.pretty"]}
    missing = [n for n in PROJECT_FILES[:3] + REQUIRED_FILES if not data[n]]
    dir_lists = {n: [p for p in dir_files(dirs[n]) if (read(p) or b"")] for n in REQUIRED_DIRS}
    missing += [n + "/" for n in REQUIRED_DIRS if not dir_lists[n]]
    details["missing"] = missing

    with tempfile.TemporaryDirectory(prefix="navswitch-verify-") as tmp:
        work = Path(tmp)
        env = kicad_env(work / "home")
        gold = kicad_facts(project_dir(work, "gold", (GOLD / f"{B}.kicad_sch").read_bytes(),
                                       (GOLD / f"{B}.kicad_pcb").read_bytes()), env)
        input_dir = work / "input"
        input_dir.mkdir()
        for item in SUPPORT + [f"{B}.kicad_pro"]:
            src = GOLD / item
            (shutil.copytree if src.is_dir() else shutil.copyfile)(src, input_dir / item)
        shutil.copyfile(INPUT_BOARD, input_dir / f"{B}.kicad_pcb")
        run([KICAD_PYTHON, "-I", str(PROBE), str(input_dir / f"{B}.kicad_pcb"), str(work / "input-probe.json")],
            work, env)
        input_probe = load_json(work / "input-probe.json")
        if not all(gold.get(k) for k in ("erc", "drc", "netlist", "probe")) or not (input_probe or {}).get("ok"):
            raise VerifierError("KiCad failed on the verifier's own gold or input project")
        gold_u4 = by_ref(gold["probe"]).get(TARGET)
        if (gold_u4 is None or abs(gold_u4["x"] - U4_POSE[0]) > 1e-6 or abs(gold_u4["y"] - U4_POSE[1]) > 1e-6
                or rot_diff(gold_u4["rot"], U4_POSE[2]) > 1e-6 or len(gold_u4["pads"]) != 16):
            raise VerifierError("the gold board's U4 is not at the pose this verifier states")
        details["baseline"] = {"erc": {f"{s}/{t}": n for (s, t), n in sorted(histogram(gold["erc"], "erc").items())},
                               "drc": {f"{s}/{t}": n for (s, t), n in
                                       sorted(histogram(gold["drc"], "violations").items())}}

        if missing:
            details["hard_fail"] = "required deliverables missing"
            return result

        mine = kicad_facts(project_dir(work, "delivered", data[f"{B}.kicad_sch"], data[f"{B}.kicad_pcb"]), env)
        probe = mine["probe"]
        sch_fp = (mine.get("sch_footprints") or {}) if mine["netlist"] else {}
        checks["u4_footprint_correct"] = sch_fp.get(TARGET) == U4_FOOTPRINT
        u4 = by_ref(probe).get(TARGET) if probe else None
        checks["u4_pcb_footprint_correct"] = bool(u4 and u4["fpid"] == U4_FOOTPRINT)
        checks["u4_placed_and_connected"] = bool(probe) and u4_gate(probe, gold["probe"], mine["drc"], details)
        details["schematic_loaded"] = mine["netlist"] is not None
        details["board_loaded"] = probe is not None
        if not all(checks.values()):
            details["hard_fail"] = "U4 is not restored, placed and connected"
            return result

        checks["local_footprint_file"] = bool(dirs["nav_local_footprints.pretty"] and read(
            dirs["nav_local_footprints.pretty"] / "PCA9554_PW_local.kicad_mod"))
        gold_fp, gold_values = gold["sch_footprints"], gold["netlist"]["components"]
        values = mine["netlist"]["components"]
        changed = sorted(r for r in gold_fp if r != TARGET and sch_fp.get(r) != gold_fp[r])
        revalued = sorted(r for r in gold_values if r != TARGET and values.get(r) != gold_values[r])
        details["changed_non_target_footprints"] = changed[:20]
        details["changed_non_target_values"] = revalued[:20]
        checks["non_target_schematic_footprints_values"] = not changed and not revalued
        checks["pcb_preserved"] = pcb_preserved(probe, gold["probe"], input_probe, details)

        problems = []
        try:
            delivered_net = fabcheck.read_netlist(data["project.net"])
            theirs, gold_nodes = delivered_net["nodes"], gold["netlist"]["nodes"]
            if theirs != gold_nodes:
                problems += sorted(f"{r}.{p}: {theirs.get((r, p))!r} where the gold has {gold_nodes.get((r, p))!r}"
                                   for (r, p) in set(theirs) | set(gold_nodes)
                                   if theirs.get((r, p)) != gold_nodes.get((r, p)))[:10]
            if delivered_net["footprints"].get(TARGET) != U4_FOOTPRINT:
                problems.append(f"U4's footprint is {delivered_net['footprints'].get(TARGET)!r}")
            problems += sorted(f"{r}: footprint {f!r} where the schematic has {sch_fp.get(r)!r}"
                               for r, f in delivered_net["footprints"].items() if f != sch_fp.get(r))[:10]
        except FabError as error:
            problems.append(str(error))
        details["netlist_problems"] = problems
        checks["netlist_matches_repair"] = not problems

        reports = {}
        for kind, source in (("erc", f"{B}.kicad_sch"), ("drc", f"{B}.kicad_pcb")):
            try:
                fabcheck.kicad_report(data[f"{kind}.json"], kind, source)
                reports[kind] = True
            except FabError as error:
                reports[kind] = False
                details[f"{kind}_report_problem"] = str(error)
        if mine["erc"] is None:
            checks["erc_no_new_findings"] = False
            details["erc_problem"] = "ERC did not run on the delivered schematic"
        else:
            extra = beyond(histogram(mine["erc"], "erc"), histogram(gold["erc"], "erc"))
            details["erc_beyond_baseline"] = extra
            checks["erc_no_new_findings"] = not extra and reports["erc"]
        drc = mine["drc"]
        extra = beyond(histogram(drc, "violations"), histogram(gold["drc"], "violations"))
        parity = collections.Counter(t for t in (i.get("type") for i in drc.get("schematic_parity", []) or [])
                                     if t not in FIELD_PARITY)
        gold_parity = collections.Counter(t for t in (i.get("type") for i in gold["drc"].get("schematic_parity", []))
                                          if t not in FIELD_PARITY)
        parity_extra = {t: n - gold_parity.get(t, 0) for t, n in parity.items() if n > gold_parity.get(t, 0)}
        details["drc_beyond_baseline"] = extra
        details["parity_beyond_baseline"] = parity_extra
        checks["drc_clean_against_baseline"] = (not extra and not parity_extra and not drc.get("unconnected_items")
                                                and reports["drc"])

        checks["gerbers"] = gerbers_ok(dir_lists["gerbers"], probe, details)
        checks["drill"] = drill_ok(dir_lists["drill"], probe, details)
        checks["placements_ipc"] = placements_ok(data, probe, details)

    score = BASE + sum(w for k, w in WEIGHTS.items() if checks.get(k))
    result["reward"] = round(min(max(score, 0.0), 1.0), 6)
    return result


if __name__ == "__main__":
    write(verify())
