"""Measure the restored board with trusted rules, then check the portable release separately."""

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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fabcheck  # noqa: E402
from fabcheck import FabError  # noqa: E402
import assembly
import manufacturing
import projectcheck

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
            facts["sch_footprints"] = facts['netlist']['footprints']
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


def histogram(report: dict, kind: str) -> collections.Counter:
    items = []
    if kind == "erc":
        for sheet in report.get("sheets", []) or []:
            items.extend(sheet.get("violations", []) or [])
    else:
        items = report.get(kind, []) or []
    return collections.Counter((str(i.get("severity")), str(i.get("type"))) for i in items if isinstance(i, dict))


# ---- scoring ---------------------------------------------------------------------------------------

def rot_diff(a: float, b: float) -> float:
    d = (a - b) % 360.0
    return round(min(d, 360.0 - d), 9)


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
        details['u4_pose_error'] = {'x_mm': u4['x'] - U4_POSE[0], 'y_mm': u4['y'] - U4_POSE[1],
                                    'degrees': rot_diff(u4['rot'], U4_POSE[2])}
        if sum(fp['ref'] == TARGET for fp in probe['footprints']) != 1 or len(u4['pads']) != 16:
            problems.append('expected one U4 with 16 pads')
        if not u4["flipped"] or u4["layer"] != "B.Cu":
            problems.append(f"U4 is on {u4['layer']}, not B.Cu")
        if any(round(abs(details['u4_pose_error'][axis]), 9) > POS_TOL for axis in ('x_mm', 'y_mm')):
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


def local_pads(part):
    angle = math.radians(part['rot'])
    cosine, sine = math.cos(angle), math.sin(angle)
    for pad in part['pads']:
        dx, dy = pad['x'] - part['x'], pad['y'] - part['y']
        yield dict(pad, x=dx*cosine - dy*sine, y=dx*sine + dy*cosine, rot=pad['rot'] - part['rot'])


def same_pads(first, second, relative=False):
    remaining = list(local_pads(second) if relative else second['pads'])
    for pad in local_pads(first) if relative else first['pads']:
        for index, other in enumerate(remaining):
            if (all(pad[key] == other[key] for key in ('number', 'net', 'shape', 'front', 'back', 'round_drill', 'plated'))
                    and all(round(abs(pad[key] - other[key]), 9) <= POS_TOL
                            for key in ('x', 'y', 'size_x', 'size_y', 'drill_x', 'drill_y'))
                    and rot_diff(pad['rot'], other['rot']) <= ROT_TOL):
                remaining.pop(index)
                break
        else:
            return False
    return not remaining


def saved_fill_ok(probe, details):
    for layer in ('F.Cu', 'B.Cu'):
        saved = probe['saved_zones']['layers'][layer]['saved_fill_mm2']
        fresh = sum(zone['filled_area_mm2'].get(layer, 0) for zone in probe['zones'] if zone['net'] == 'GND')
        if not saved or not math.isclose(saved, fresh, rel_tol=manufacturing.FILL_TOL):
            details['saved_fill_problem'] = f'{layer}: GND area saved {saved:.3f}, refilled {fresh:.3f} mm²'
            return False
    return True


def pcb_preserved(probe: dict, gold_probe: dict, input_probe: dict, details: dict) -> bool:
    problems = []
    remaining = [fp for fp in probe['footprints'] if fp['ref'] != TARGET]
    for fp in input_probe['footprints']:
        for index, got in enumerate(remaining):
            if (all(got[key] == fp[key] for key in ('ref', 'layer', 'fpid'))
                    and abs(got['x'] - fp['x']) <= POS_TOL and abs(got['y'] - fp['y']) <= POS_TOL
                    and rot_diff(got['rot'], fp['rot']) <= ROT_TOL and same_pads(got, fp)):
                remaining.pop(index)
                break
        else:
            problems.append(f"{fp['ref']}: footprint, pose or pad/drill geometry or nets changed")
    if remaining:
        problems.append(f"unmatched board footprints: {[fp['ref'] for fp in remaining][:10]}")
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


def layer_files(files, reader):
    job, texts = {}, {}
    for path in files:
        data = reader(path)
        if not data:
            continue
        if path.suffix.lower() == '.gbrjob':
            job.update(fabcheck.gbrjob_functions(data))
        else:
            texts[path.name] = fabcheck.text_of(data)
    layers = {}
    for name, text in texts.items():
        kind = fabcheck.classify_function(fabcheck.gerber_function(text) or job.get(name))
        if kind:
            layers.setdefault(kind, {})[name] = text
    return layers


def reference_plots(directory, env):
    command = ['kicad-cli', 'pcb', 'export', 'gerbers', '--layers',
               'F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,Edge.Cuts', '--check-zones',
               '--exclude-refdes', '--exclude-value', '-o', 'plots/', f'{B}.kicad_pcb']
    if not run(command, directory, env):
        return None
    layers = layer_files((directory / 'plots').iterdir(), Path.read_bytes)
    if set(manufacturing.LAYERS) - layers.keys():
        return None
    try:
        return {kind: manufacturing.plot(next(iter(layers[kind].values()))) for kind in manufacturing.LAYERS}
    except (FabError, ValueError, OverflowError, IndexError):
        return None


def gerbers_ok(layers, expected, probe, details):
    details['gerber_layers'] = {kind: list(files) for kind, files in layers.items()}
    pads = by_ref(probe)[TARGET]['pads']
    for origin in manufacturing.origins(probe):
        try:
            for kind in manufacturing.LAYERS:
                if kind not in layers:
                    raise FabError(f'missing {kind}')
                for text in layers[kind].values():
                    actual = manufacturing.plot(text, origin)
                    manufacturing.compare_plot(actual, expected[kind], kind, pads)
                if kind == 'outline':
                    details['plot_origin_mm'] = origin
            details.pop('gerber_problem', None)
            return True
        except (FabError, ValueError, IndexError, OverflowError) as error:
            if 'plot_origin_mm' in details or origin == (0, 0):
                details['gerber_problem'] = str(error)
            if 'plot_origin_mm' in details:
                break
    return False


def drill_ok(files, probe, details):
    hits = []
    details['drill_files'] = {}
    details['board_holes'] = len(probe['holes']) + len(probe['vias'])
    for path in files:
        data = read(path)
        if not data or not (path.suffix.lower() == '.drl' or data.lstrip().startswith(b'M48')):
            continue
        try:
            drilled = manufacturing.excellon(fabcheck.text_of(data))
        except (FabError, KeyError, ValueError, OverflowError) as error:
            details['drill_problem'] = f'{path.name}: {error}'
            return False
        details['drill_files'][path.name] = len(drilled)
        hits.extend(drilled)
    for origin in manufacturing.origins(probe):
        if manufacturing.drill_matches(hits, manufacturing.board_drills(probe, origin)):
            details['drill_origin_mm'] = origin
            if details.get('plot_origin_mm', origin) == origin:
                return True
            details['drill_problem'] = 'holes and outline use different origins'
            return False
    details['drill_problem'] = 'hole locations, diameters, slots, plating or counts differ from board'
    return False


def delivered_paths():
    project = find(PROJECT_FILES[0])
    root = project.parent if project else OUTPUT
    paths = {name: root / name for name in PROJECT_FILES}
    paths.update({name: find(name) for name in REQUIRED_FILES})
    return root, paths


def _grade() -> dict:
    details: dict = {}
    checks: dict = {}
    result = {"reward": 0.0, "checks": checks, "details": details}

    root, paths = delivered_paths()
    data = {name: read(path) for name, path in paths.items()}
    dirs = {name: find(name, want_dir=True) for name in REQUIRED_DIRS}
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

        gold_fp, gold_values = gold["sch_footprints"], gold["netlist"]["components"]
        try:
            if sch_fp.get('SW2') != gold_fp['SW2'] or not same_pads(u4, gold_u4, relative=True):
                raise FabError('incompatible switch assignment or U4 pad geometry')
            projectcheck.local_project(data, B, GOLD, lambda name: read(root / name), gold_fp)
            checks['local_footprint_file'] = True
        except (FabError, LookupError, TypeError, ValueError, RecursionError) as error:
            checks['local_footprint_file'] = False
            details['library_problem'] = str(error)
        values = mine["netlist"]["components"]
        changed = sorted(ref for ref in gold_fp.keys() | sch_fp.keys()
                         if ref != TARGET and sch_fp.get(ref) != gold_fp.get(ref))
        revalued = sorted(r for r in gold_values if r != TARGET and values.get(r) != gold_values[r])
        details["changed_non_target_footprints"] = changed[:20]
        details["changed_non_target_values"] = revalued[:20]
        checks["non_target_schematic_footprints_values"] = not changed and not revalued
        checks["pcb_preserved"] = pcb_preserved(probe, gold["probe"], input_probe, details)

        problems = []
        try:
            delivered_net = fabcheck.read_netlist(data["project.net"])
            problems = projectcheck.netlist_problems(delivered_net, mine['netlist'], gold['netlist'])
        except FabError as error:
            problems.append(str(error))
        details["netlist_problems"] = problems
        checks["netlist_matches_repair"] = not problems

        reports = {}
        baseline_settings = load_json(GOLD / PROJECT_FILES[0])
        if not baseline_settings:
            raise VerifierError('could not read trusted project settings')
        for kind, source in (("erc", f"{B}.kicad_sch"), ("drc", f"{B}.kicad_pcb")):
            try:
                projectcheck.check_rule_settings(json.loads(data[PROJECT_FILES[0]]), baseline_settings, kind)
                report = fabcheck.kicad_report(data[f"{kind}.json"], kind, source)
                if mine[kind] is not None:
                    projectcheck.reconcile_report(report, mine[kind], kind)
                reports[kind] = True
            except (FabError, LookupError, ValueError, TypeError, AttributeError, RecursionError) as error:
                reports[kind] = False
                details[f"{kind}_report_problem"] = str(error)
        if mine["erc"] is None:
            checks["erc_no_new_findings"] = False
            details["erc_problem"] = "ERC did not run on the delivered schematic"
        else:
            extra = projectcheck.differences(projectcheck.findings(mine['erc'], 'erc'),
                                             projectcheck.findings(gold['erc'], 'erc'))
            details["erc_beyond_baseline"] = extra
            checks["erc_no_new_findings"] = not extra and reports["erc"]
        drc = mine["drc"]
        extra, parity_extra = [projectcheck.differences(projectcheck.findings(drc, section),
                                                        projectcheck.findings(gold['drc'], section))
                               for section in ('violations', 'schematic_parity')]
        details["drc_beyond_baseline"] = extra
        details["parity_beyond_baseline"] = parity_extra
        mismatches = sorted(ref for ref, part in assembly.electrical(probe).items()
                            if part['value'] != values.get(ref))
        details['board_value_mismatches'] = mismatches[:20]
        checks["drc_clean_against_baseline"] = (not extra and not parity_extra and not mismatches
                                                and not drc.get("unconnected_items") and reports["drc"])

        expected = reference_plots(work / 'delivered', env)
        if expected is None:
            if reference_plots(work / 'gold', env) is None:
                raise VerifierError('could not produce readable plots of the verifier reference')
            checks['gerbers'] = False
            details['gerber_problem'] = 'could not produce readable plots of the submitted board'
        else:
            checks['gerbers'] = gerbers_ok(layer_files(dir_lists['gerbers'], read), expected, probe, details)
            if not saved_fill_ok(probe, details):
                checks['gerbers'] = False
        checks["drill"] = drill_ok(dir_lists["drill"], probe, details)
        checks["placements_ipc"] = assembly.placements_ok(data, probe, details)

    score = BASE + sum(w for k, w in WEIGHTS.items() if checks.get(k))
    result["reward"] = round(min(max(score, 0.0), 1.0), 6)
    return result


def json_details(value):
    if isinstance(value, dict):
        return {key: json_details(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_details(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def verify() -> dict:
    result = _grade()
    result['details'] = json_details(result['details'])
    return result


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
