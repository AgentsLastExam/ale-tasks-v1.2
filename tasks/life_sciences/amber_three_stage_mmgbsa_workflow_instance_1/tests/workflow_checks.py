"""Semantic checks for the authored Amber stages and the MMGBSA report.

v1.1's tasks/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/scripts/workflow_checks.py
(2e91edd), with these changes:

- cpptraj is read with cpptraj's semantics (cpptraj_effects): `parm <file> [tag]` loads a
  topology, and loading a file already present without a new tag does nothing (cpptraj warns and
  skips it); `parmstrip <mask>`, `parmwrite out <file>` and `trajin` act on the topology that
  `parm <name|[tag]>` or `parmindex <n>` selects, by default the first one; `trajout <file>`
  writes the frames left by every `strip <mask>` action. So a split that reloads the same file
  without tags or a reset (a 0-atom ligand in cpptraj 6.18.1) fails. `clear all` resets
  in-memory state but not written products.
- LEaP: ff14SB must be loaded before `loadpdb` (without it LEaP cannot type a single atom), and the
  mbondi3 radii must be in force at `saveamberparm` (LEaP assigns radii when it saves; setting
  them after loadpdb writes an identical prmtop). Sourcing another leaprc (water, GAFF) no longer
  undoes ff14SB. Units made by `combine` and `copy`, and PDB files cpptraj writes with
  `trajout`, keep their receptor/ligand roles, so receptor and ligand topologies may be built by
  LEaP from chain PDBs.
- submit_min.sh must build the complex: a reachable LEaP run that loads complex_structure.pdb and
  saves the topology and coordinates the first minimization reads (v1.1 accepted prebuilt files
  and no build at all). The starting coordinates are any coordinates that build produced, under
  any name (v1.1 required `<basename>.inpcrd`).
- &cntrl variables in generated MD input must be names sander or pmemd reads
  (amber_cntrl_variables.json: the union of sander's `namelist /cntrl/` in AmberTools 23 and
  pmemd's in Amber 24); ntb defaults to 0 when igb > 0, as in Amber (v1.1 assumed 1); `-O` is
  not required; any bash shebang is accepted. LEaP's `set default PBRadii mbondi3` is compared
  without case, option and value, as LEaP does (`pbradii`, `MBONDI3` write the same prmtop; v1.1
  accepted only PBRadii and PBradii with mbondi3).
- Masks: Amber atom-number masks (`@1-4765`, `@4766-15228`) count when the atoms they select are
  exactly chain A (atoms 1-4765 of the built complex), chains B and C (4766-15228) or the whole
  complex; any other atom selection fails, as in v1.1, which accepted residue and chain masks only.
- The report: the averages of the Differences table (VDWAALS, EEL, EGB, ESURF, DELTA G gas,
  DELTA G solv, DELTA TOTAL) must agree with an independent calculation within 0.1 kcal/mol and
  the DELTA TOTAL standard deviation and standard error of the mean within 0.05 kcal/mol (see
  check_reference). v1.1 only required DELTA TOTAL in [-130, -100], which stays as a first gate.
"""

from __future__ import annotations

import json
import math
import posixpath
import re
import shlex
from functools import lru_cache
from pathlib import Path

from workflow_parser import (
    BASE_DIR,
    SCRIPT_DIR,
    Command,
    ContractError,
    Product,
    Shell,
    leap_commands,
    namelists,
    number,
    options,
    path,
)

SYSTEM_BASENAME = "GLN_phb2_parl_pgam5_model_0"
RECEPTOR = frozenset(range(1, 300))
LIGAND = frozenset(range(300, 965))
COMPLEX = RECEPTOR | LIGAND
STAGED_TRAJECTORY = Product("staged:trajectory", COMPLEX)
STRUCTURE = "complex_structure.pdb"
STAGES = ("submit_min.sh", "submit_prod.sh", "submit_mmgbsa.sh")
CNTRL_VARIABLES = frozenset(
    json.loads((Path(__file__).with_name("amber_cntrl_variables.json")).read_text())["variables"]
)
# Atom numbers of the complex LEaP builds from complex_structure.pdb with ff14SB (hydrogens added):
# chain A is atoms 1-4765 (residues 1-299), chains B and C atoms 4766-15228 (residues 300-964).
ATOMS = 15228
RECEPTOR_ATOMS = frozenset(range(1, 4766))
LIGAND_ATOMS = frozenset(range(4766, ATOMS + 1))
DIFFERENCE_ROWS = ("VDWAALS", "EEL", "EGB", "ESURF", "DELTA G gas", "DELTA G solv", "DELTA TOTAL")
SHEBANG = re.compile(r"#!\s*(?:\S*/)?(?:env\s+(?:-\S+\s+)*)?bash(?:\s[^\n]*)?")


class _StageShell(Shell):
    def __init__(self, script, files, products, directories, *, cwd, name, assumed_files=frozenset()):
        self.builds = {}
        self.requested = set()
        self.measurements = {}
        super().__init__(script, files, products, directories, cwd=cwd, name=name, assumed_files=assumed_files)

    def retains(self, product, basename):
        return any(value is product and posixpath.basename(key) == basename
                   for key, value in self.products.items())

    def tool_outputs(self, command: Command) -> None:
        executable = posixpath.basename(command.argv[0])
        flags = options(command.argv)
        if executable == "pmemd.cuda":
            mode, length, params = _md_control(command, flags)
            outputs = {"-o": "log", "-r": "restart"}
            if not mode and _writes_trajectory(params, length):
                outputs["-x"] = "trajectory"
            for option, kind in outputs.items():
                if option in flags:
                    command.outputs[path(flags[option], command.cwd)] = Product(f"{executable}:{kind}")
        elif executable == "MMPBSA.py":
            command.outputs[path(flags["-o"], command.cwd)] = Product("report")
        else:
            if executable == "ante-MMPBSA.py" and "-c" in flags:
                self.requested.add(path(flags["-c"], command.cwd))
            for pair in _topology_command(command, flags):
                self.builds[pair] = frozenset(self.file_tests)


@lru_cache(maxsize=16)
def _resolve_stages(scripts: tuple[str | None, ...]) -> tuple[dict, list[str]]:
    primary = _check_stages(scripts, BASE_DIR)
    if not primary[1]:
        return primary
    alternate = _check_stages(scripts, SCRIPT_DIR)
    return min((primary, alternate), key=lambda result: len(result[1]))


def _check_stages(scripts, cwd):
    shells, errors, text_files = {}, [], {}
    input_dir = BASE_DIR + "/input"
    products = {
        path("prod.mdcrd", input_dir): STAGED_TRAJECTORY,
        path(STRUCTURE, input_dir): Product("staged:pdb", COMPLEX),
        path("input_environment_spec.md", input_dir): Product("staged:spec"),
        path("task_sop.md", input_dir): Product("staged:spec"),
    }
    directories = {input_dir, BASE_DIR + "/software", SCRIPT_DIR, BASE_DIR}
    for name, script in zip(STAGES, scripts):
        if script is None:
            continue
        try:
            initial = text_files, products, directories
            shell = _StageShell(script, *initial, cwd=cwd, name=name)
            if name == STAGES[2]:
                shell = _resolve_prebuilt_checks(shell, shells, script, initial, cwd)
            shells[name] = shell
            text_files, products, directories = shell.files, shell.products, shell.directories
            if name == STAGES[0] or (name == STAGES[2] and "tleap" in script):
                _check_guards(script, initial, shells, cwd, name)
        except (ContractError, KeyError, ValueError, IndexError) as error:
            errors.append(f"{name}:{error}")
    return shells, errors + _check_calls(shells)


def _atom_mask(mask: str) -> frozenset[int]:
    atoms = set()
    for span in mask[1:].split(","):
        parts = span.split("-")
        if not all(part.isdigit() for part in parts) or len(parts) > 2:
            raise ContractError("unsupported atom mask")
        start, end = int(parts[0]), int(parts[-1])
        if not 1 <= start <= end <= ATOMS:
            raise ContractError("atom mask outside supplied complex")
        atoms.update(range(start, end + 1))
    for selected, residues in ((RECEPTOR_ATOMS, RECEPTOR), (LIGAND_ATOMS, LIGAND), (RECEPTOR_ATOMS | LIGAND_ATOMS, COMPLEX)):
        if atoms == selected:
            return residues
    raise ContractError("atom mask does not select chain A, chains B+C or the complex")


def mask_residues(mask: str) -> frozenset[int]:
    mask = mask.strip().strip("\"'").replace(" ", "")
    if mask.startswith("!"):
        return COMPLEX - mask_residues(mask[1:].strip("()"))
    if mask.startswith("@"):
        return _atom_mask(mask)
    if "|" in mask:
        return frozenset().union(*(mask_residues(part) for part in mask.split("|")))
    if mask.startswith("::"):
        chains = {"A": RECEPTOR, "B": frozenset(range(300, 677)), "C": frozenset(range(677, 965))}
        try:
            return frozenset().union(*(chains[chain] for chain in mask[2:].split(",")))
        except KeyError as error:
            raise ContractError("invalid chain mask") from error
    if not mask.startswith(":"):
        raise ContractError("expected a residue or chain mask")
    residues = set()
    for span in mask[1:].split(","):
        parts = span.split("-")
        if not all(part.isdigit() for part in parts) or len(parts) > 2:
            raise ContractError("unsupported residue mask")
        start, end = int(parts[0]), int(parts[-1])
        if not 1 <= start <= end <= 964:
            raise ContractError("residue mask outside supplied complex")
        residues.update(range(start, end + 1))
    return frozenset(residues)


def mmgbsa_parameters(text: str) -> dict[str, dict]:
    groups = namelists(text, mmpbsa=True)
    if "gb" not in groups:
        raise ContractError("missing active &gb namelist")
    general, gb = groups.get("general", {}), groups["gb"]
    for params, names in (
        (gb, {"igb", "saltcon", "molsurf", "surften", "surfoff", "ifqnt", "probe", "msoffset"}),
        (
            general,
            {
                "startframe",
                "endframe",
                "interval",
                "entropy",
                "receptor_mask",
                "ligand_mask",
                "keep_files",
                "verbose",
                "netcdf",
                "use_sander",
                "search_path",
                "debug_printlevel",
                "full_traj",
                "strip_mask",
            },
        ),
    ):
        for key in list(params):
            candidates = [
                name for name in names if name == key or len(key) >= 4 and name.startswith(key)
            ]
            if len(candidates) != 1:
                raise ContractError(f"unknown or ambiguous MMPBSA parameter: {key}")
            name = candidates[0]
            if name != key:
                if name in params:
                    raise ContractError(f"duplicate MMPBSA parameter: {name}")
                params[name] = params.pop(key)
    for key, expected in {"igb": 8, "saltcon": 0.150}.items():
        if number(gb.get(key)) != expected:
            raise ContractError(f"MMGBSA {key} must equal {expected}")
    for key, expected in {"molsurf": 0, "surften": 0.0072, "surfoff": 0, "ifqnt": 0}.items():
        if number(gb.get(key, expected)) != expected:
            raise ContractError(f"MMGBSA {key} must equal {expected}")
    for key, expected in {"startframe": 1, "interval": 1, "entropy": 0}.items():
        if number(general.get(key, expected)) != expected:
            raise ContractError(f"MMGBSA {key} must equal {expected}")
    end = number(general.get("endframe", 9999999))
    if end is None or end < 250 or not end.is_integer():
        raise ContractError("MMGBSA must analyze all 250 staged frames")
    for key, expected in {"receptor_mask": RECEPTOR, "ligand_mask": LIGAND}.items():
        if key in general and mask_residues(str(general[key])) != expected:
            raise ContractError(f"incorrect MMGBSA {key}")
    if any(name not in {"general", "gb", "decomp"} for name in groups):
        raise ContractError("MMGBSA must use the unmutated classical single-trajectory calculation")
    return groups


def parse_delta_total(text: str | None) -> float | None:
    rows = [
        line.split()
        for line in (text or "").splitlines()
        if line.upper().split()[:2] == ["DELTA", "TOTAL"]
    ]
    if len(rows) != 1 or len(rows[0]) != 5:
        return None
    try:
        values = [float(value.lower().replace("d", "e")) for value in rows[0][2:]]
    except ValueError:
        return None
    if not all(math.isfinite(value) for value in values) or any(value < 0 for value in values[1:]):
        return None
    return values[0]


def _prebuilt_role(filename: str) -> frozenset | None:
    basename = posixpath.basename(filename)
    if basename in {SYSTEM_BASENAME + ".prmtop", SYSTEM_BASENAME + "_hmr.prmtop"}:
        return COMPLEX
    for suffix, role in {
        "A": RECEPTOR,
        "rec": RECEPTOR,
        "receptor": RECEPTOR,
        "receptor_A": RECEPTOR,
        "BC": LIGAND,
        "lig": LIGAND,
        "ligand": LIGAND,
        "ligand_BC": LIGAND,
    }.items():
        if basename == f"{SYSTEM_BASENAME}_{suffix}.prmtop":
            return role
    return None


def cpptraj_effects(content: str, cwd: str, products: dict, preload: str | None = None) -> dict:
    outputs = {}

    def read(filename: str) -> Product:
        product = outputs.get(filename, products.get(filename))
        if product is None:
            raise ContractError(f"missing cpptraj input: {filename}")
        return product

    def load(filename: str, tag: str | None) -> dict:
        product = read(filename)
        if not product.kind.endswith((":pdb", ":topology")):
            raise ContractError(f"not a cpptraj topology: {filename}")
        return {"path": filename, "tag": tag, "role": product.role}

    loaded: list[dict] = []
    if preload is not None:
        loaded.append(load(path(preload, cwd), None))
    strips: list[frozenset] = []
    trajectory = None

    def select(words: list[str]) -> dict:
        if not loaded:
            raise ContractError("cpptraj command before any topology is loaded")
        if "parmindex" in words[1:-1]:
            index = words[words.index("parmindex", 1) + 1]
            if not index.isdigit() or int(index) >= len(loaded):
                raise ContractError("cpptraj parmindex out of range")
            return loaded[int(index)]
        if "parm" in words[1:-1]:
            name = words[words.index("parm", 1) + 1]
            for entry in loaded:
                if name == entry["tag"] or (
                    not name.startswith("[")
                    and (path(name, cwd) == entry["path"] or name == posixpath.basename(entry["path"]))
                ):
                    return entry
            raise ContractError(f"cpptraj topology not loaded: {name}")
        return loaded[0]

    for line in content.splitlines():
        words = shlex.split(line, comments=True)
        if not words:
            continue
        keyword = words[0]
        if words == ["clear", "all"]:
            loaded.clear()
            strips.clear()
            trajectory = None
        elif keyword == "parm":
            if len(words) < 2:
                raise ContractError("cpptraj parm without a file")
            file = path(words[1], cwd)
            tags = [word for word in words[2:] if word.startswith("[") and word.endswith("]")]
            tag = tags[0] if tags else None
            if tag is None and any(entry["path"] == file for entry in loaded):
                continue
            if tag is not None and any(entry["tag"] == tag for entry in loaded):
                raise ContractError(f"cpptraj tag used twice: {tag}")
            loaded.append(load(file, tag))
        elif keyword == "parmstrip" and len(words) >= 2:
            entry = select(words)
            entry["role"] -= mask_residues(words[1])
        elif keyword == "parmwrite" and "out" in words[1:-1]:
            entry = select(words)
            target = path(words[words.index("out", 1) + 1], cwd)
            outputs[target] = Product("cpptraj:topology", entry["role"])
        elif keyword == "trajin" and len(words) >= 2:
            source = read(path(words[1], cwd))
            trajectory = select(words)
            if not source.kind.endswith((":pdb", ":trajectory", ":coordinates", ":restart")):
                raise ContractError("not a cpptraj coordinate input")
            if source.role and source.role != trajectory["role"]:
                raise ContractError("cpptraj topology and coordinate roles differ")
        elif keyword == "strip" and len(words) >= 2:
            strips.append(mask_residues(words[1]))
        elif keyword == "trajout" and len(words) >= 2:
            role = trajectory["role"] if trajectory is not None else None
            kind = "pdb" if words[1].lower().endswith(".pdb") or "pdb" in words else "coordinates"
            outputs[path(words[1], cwd)] = Product(
                f"cpptraj:{kind}", (role or frozenset()) - frozenset().union(*strips)
            )
    return outputs


def _topology_command(command: Command, flags: dict) -> list:
    executable = posixpath.basename(command.argv[0])
    outputs = command.outputs
    if executable == "ante-MMPBSA.py":
        source = command.products.get(path(flags["-p"], command.cwd))
        if not source or not source.kind.endswith(":topology") or source.role != COMPLEX:
            raise ContractError("ante-MMPBSA input is not the built complex topology")
        if flags.get("--radii", "mbondi3").lower() != "mbondi3":
            raise ContractError("MMGBSA topology radii must be mbondi3")
        if flags.get("-s"):
            if not re.fullmatch(r":(?:WAT|HOH|Na\+|Cl-|K\+)(?:,(?:WAT|HOH|Na\+|Cl-|K\+))*", flags["-s"]):
                if mask_residues(flags["-s"]):
                    raise ContractError("ante-MMPBSA strip removes part of the complex")
            outputs[path(flags["-c"], command.cwd)] = Product("ante:topology", COMPLEX)
            if not {"-m", "-n", "-r", "-l"}.intersection(flags):
                return []
        if ("-m" in flags) == ("-n" in flags):
            raise ContractError("provide exactly one receptor or ligand split mask")
        selected = mask_residues(flags.get("-m", flags.get("-n", "")))
        receptor = selected if "-m" in flags else COMPLEX - selected
        outputs[path(flags["-r"], command.cwd)] = Product("ante:topology", receptor)
        outputs[path(flags["-l"], command.cwd)] = Product("ante:topology", COMPLEX - receptor)
        return []
    key = "-i" if executable == "cpptraj" else "-f"
    content = command.files.get(path(flags[key], command.cwd)) if key in flags else command.stdin
    if content is None:
        raise ContractError(f"missing {executable} input")
    if executable == "cpptraj":
        outputs.update(cpptraj_effects(content, command.cwd, command.products, flags.get("-p")))
        return []
    builds = []
    units: dict[str, frozenset] = {}
    force_field = radii = False
    for words in leap_commands(content):
        head = words[0].lower()
        if head == "quit":
            break
        if head == "source" and len(words) == 2:
            leaprc = posixpath.basename(words[1])
            if leaprc.startswith("leaprc.protein.") or leaprc.startswith("leaprc.ff"):
                force_field = leaprc == "leaprc.protein.ff14SB"
        if (
            len(words) >= 3
            and head == "set"
            and words[1].lower() == "default"
            and words[2].lower() == "pbradii"
        ):
            radii = [word.lower() for word in words[3:]] == ["mbondi3"]
        if len(words) == 4 and words[1] == "=" and words[2].lower() == "loadpdb":
            if not force_field:
                raise ContractError("MMGBSA build must use ff14SB and mbondi3")
            filename = path(words[3], command.cwd)
            structure = outputs.get(filename, command.products.get(filename))
            if not structure or not structure.kind.endswith(":pdb") or not structure.role:
                raise ContractError(f"loadpdb input is not derived from the staged structure: {filename}")
            units[words[0]] = structure.role
        elif len(words) >= 4 and words[1] == "=" and words[2].lower() == "combine":
            members = [word.strip("{}") for word in words[3:]]
            units[words[0]] = frozenset().union(*(units[member] for member in members if member))
        elif len(words) == 4 and words[1] == "=" and words[2].lower() == "copy":
            units[words[0]] = units[words[3]]
        if head == "savepdb" and len(words) == 3:
            outputs[path(words[2], command.cwd)] = Product("tleap:pdb", units[words[1]])
        if head == "saveamberparm" and len(words) == 4:
            if not (force_field and radii):
                raise ContractError("MMGBSA build must use ff14SB and mbondi3")
            role = units[words[1]]
            topology, coordinates = (path(word, command.cwd) for word in words[2:4])
            outputs[topology] = Product("tleap:topology", role)
            outputs[coordinates] = Product("tleap:coordinates", role)
            if role == COMPLEX:
                builds.append((topology, coordinates))
    return builds


@lru_cache(maxsize=64)
def _cntrl(content: str) -> dict:
    params = namelists(content).get("cntrl", {})
    unknown = sorted(key for key in params if key not in CNTRL_VARIABLES)
    if unknown:
        raise ContractError(f"unknown &cntrl variable: {', '.join(unknown)}")
    return params


def _md_control(command, flags):
    filename = path(flags["-i"], command.cwd)
    if filename not in command.files:
        raise ContractError(f"missing MD control file at use: {filename}")
    params = _cntrl(command.files[filename])
    mode = number(params.get("imin", 0))
    if (mode not in {0, 1} or number(params.get("ntb", 0)) != 0
            or number(params.get("igb")) not in {1, 2, 5, 7, 8}):
        raise ContractError("incorrect implicit-solvent MD stage")
    length = number(params.get("maxcyc" if mode else "nstlim", 1))
    if length is None or length <= 0 or not length.is_integer():
        raise ContractError("MD stage must have a positive integer step count")
    if not mode and (number(params.get("dt", 1)) or 0) <= 0:
        raise ContractError("MD time step must be positive")
    return mode, int(length), params


def _writes_trajectory(params, length):
    interval = number(params.get("ntwx"))
    return interval is not None and interval.is_integer() and 0 < interval <= length


def _check_md(shell, name, previous_restart):
    preparation = name == STAGES[0]
    runs = [cmd for cmd in shell.commands if posixpath.basename(cmd.argv[0]) == "pmemd.cuda"]
    if (preparation and len(runs) < 2) or (not preparation and len(runs) != 1):
        raise ContractError("missing minimization/equilibration or single production command")
    cycles = steps = 0
    multistep_modes = set()
    for command in runs:
        flags = options(command.argv)
        if not {"-i", "-p", "-c", "-o", "-r"} <= flags.keys():
            raise ContractError("missing MD options")
        topology = command.products.get(path(flags["-p"], command.cwd))
        if not topology or not topology.kind.endswith(":topology") or topology.role != COMPLEX:
            raise ContractError("MD topology is not a built full complex at use")
        coordinates = command.products.get(path(flags["-c"], command.cwd))
        if previous_restart is None:
            if not coordinates or coordinates.kind != "tleap:coordinates" or coordinates.role != COMPLEX:
                raise ContractError("incorrect starting coordinates")
        elif coordinates is not previous_restart:
            raise ContractError("broken restart handoff between MD stages")
        if "-ref" in flags:
            reference = command.products.get(path(flags["-ref"], command.cwd))
            if not reference or not (reference.kind == "pmemd.cuda:restart" or
                                     reference.kind == "tleap:coordinates" and reference.role == COMPLEX):
                raise ContractError("missing or invalid MD reference coordinates at use")
        previous_restart = command.outputs[path(flags["-r"], command.cwd)]
        if previous_restart.kind != "pmemd.cuda:restart":
            raise ContractError("MD restart overwritten by another output")
        mode, length, params = _md_control(command, flags)
        if length > 1:
            multistep_modes.add(mode)
        if mode:
            if not preparation or steps:
                raise ContractError("minimization must precede preparation MD and production")
            cycles += length
        else:
            steps += length
        if not preparation:
            expected = {"-o": "prod.out", "-r": "prod.rst", "-x": "prod.mdcrd"}
            if not expected.keys() <= flags.keys():
                raise ContractError("incorrect production output wiring")
            if not _writes_trajectory(params, length) or number(params.get("ntwprt", 0)) not in {0, ATOMS}:
                raise ContractError("production must write full-system trajectory frames within the run")
            if len(command.outputs) != len(expected):
                raise ContractError("overlapping production output paths")
            for option, basename in expected.items():
                if not shell.retains(command.outputs[path(flags[option], command.cwd)], basename):
                    raise ContractError("missing or overwritten production output")
            shell.measurements.update(steps=length, scheduled_frames=length // int(params["ntwx"]))
    if preparation:
        shell.measurements.update(minimization_cycles=cycles, preparation_steps=steps)
        if multistep_modes != {0, 1}:
            raise ContractError("missing or trivial minimization or preparation MD phase")
    return previous_restart


def _preparation_pairs(shell):
    pairs = {pair: pair for pair in shell.builds}
    origins = {}
    for command in shell.commands:
        if posixpath.basename(command.argv[0]) == "pmemd.cuda":
            flags = options(command.argv)
            used = tuple(path(flags[key], command.cwd) for key in ("-p", "-c"))
            saved = tuple(origins.get(command.products.get(alias)) for alias in used)
            if saved in pairs:
                pairs.setdefault(used, saved)
            break
        origins.update({product: target for target, product in command.outputs.items()})
    return pairs


def _check_guards(script, initial, shells, cwd, name):
    files, products, directories = initial
    shell = shells[name]
    pairs = _preparation_pairs(shells[STAGES[0]]) if STAGES[0] in shells else {}
    pairs.update({pair: pair for pair in shell.builds})
    for pair, saved in pairs.items():
        if not shell.builds.get(saved, shell.file_tests).intersection(pair):
            continue
        base = {key: value for key, value in products.items() if key not in pair}
        existing = (Product("tleap:topology", COMPLEX), Product("tleap:coordinates", COMPLEX))
        for present in ((), (0,), (1,), (0, 1)):
            seeded = {**base, **{pair[index]: existing[index] for index in present}}
            trial = shell if seeded == products else _StageShell(
                script, files, seeded, directories, cwd=cwd, name=name, assumed_files=shell.assumed_files
            )
            rebuilt = saved in trial.builds or pair in trial.builds
            if not present and name == STAGES[2] and not rebuilt:
                break
            if rebuilt != (len(present) < 2):
                raise ContractError("build guard must rebuild with either file missing and skip a complete pair")
            if name == STAGES[0]:
                _check_md(trial, name, None)


def check_workflow(files: dict[str, str], diagnostics: dict | None = None) -> list[str]:
    shells, resolution_errors = _resolve_stages(tuple(files.get(name) for name in STAGES))
    errors = list(resolution_errors)
    for name in STAGES:
        if name not in files:
            continue
        text = files[name]
        if not SHEBANG.fullmatch(text.partition("\n")[0]):
            errors.append(f"{name}:missing bash shebang")
        prefix = []
        for line in text.splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                break
            prefix.append(line)
        if not any(line.startswith("#SBATCH ") for line in prefix):
            errors.append(f"{name}:missing active sbatch directives")
    if diagnostics is not None:
        diagnostics.update({name: shell.measurements for name, shell in shells.items()})
    return errors


def _check_calls(shells):
    errors = []
    if "submit_min.sh" in shells and not shells["submit_min.sh"].builds:
        errors.append(
            "submit_min.sh:missing a tleap build that loads complex_structure.pdb and saves the complex topology and coordinates"
        )
    previous_restart = None
    for name in ("submit_min.sh", "submit_prod.sh"):
        if name not in shells:
            continue
        try:
            previous_restart = _check_md(shells[name], name, previous_restart)
        except (ContractError, KeyError, ValueError) as error:
            errors.append(f"{name}:{error}")
    shell = shells.get("submit_mmgbsa.sh")
    if shell is not None:
        try:
            runs = [
                command
                for command in shell.commands
                if posixpath.basename(command.argv[0]) == "MMPBSA.py"
            ]
            if len(runs) != 1:
                raise ContractError("must invoke exactly one active MMPBSA.py calculation")
            run = runs[0]
            flags = options(run.argv)
            assumptions = {}
            for key, role in {"-cp": COMPLEX, "-rp": RECEPTOR, "-lp": LIGAND}.items():
                topology = path(flags[key], run.cwd)
                product = run.products.get(topology)
                if product is None and _prebuilt_role(topology) == role:
                    if _may_assume_prebuilt(topology, role, shells, run):
                        assumptions[key] = topology
                        continue
                if not product or not product.kind.endswith(":topology"):
                    raise ContractError(f"missing or overwritten {key} topology product")
                if product.role != role:
                    raise ContractError(f"incorrect {key} topology role")
            if not shell.assumed_files.issubset(assumptions.values()):
                raise ContractError("file test assumes an undeclared prebuilt analysis input")
            if assumptions:
                shell.measurements["assumed_prebuilt"] = list(assumptions)
            if not shell.retains(run.outputs[path(flags["-o"], run.cwd)], "FINAL_RESULTS_MMGBSA.dat"):
                raise ContractError("missing or overwritten MMGBSA report product")
            if any(
                option in flags
                for option in {"-yr", "-yl", "-use-mdins", "-make-mdins", "-rewrite-output"}
            ):
                raise ContractError("must calculate from the staged single trajectory")
            trajectory = path(flags["-y"], run.cwd)
            if run.products.get(trajectory) is not STAGED_TRAJECTORY:
                raise ContractError("MMGBSA trajectory is not the unmodified staged input")
            content = run.files.get(path(flags["-i"], run.cwd))
            if content is None:
                raise ContractError("MMGBSA -i is not wired to generated namelist content")
            mmgbsa_parameters(content)
        except (ContractError, KeyError, ValueError) as error:
            errors.append(f"submit_mmgbsa.sh:{error}")
    return errors


def _resolve_prebuilt_checks(shell, earlier, script, initial, cwd):
    """Try declared external inputs only if file tests prevented analysis on the ordinary path."""
    while not any(posixpath.basename(cmd.argv[0]) == "MMPBSA.py" for cmd in shell.commands):
        known = {**earlier, STAGES[2]: shell}
        candidates = {target for target in shell.file_tests - shell.assumed_files
                      if (role := _prebuilt_role(target)) and _may_assume_prebuilt(target, role, known, None)}
        assumed = shell.assumed_files.union(candidates)
        if not candidates or len(assumed) > 3:
            break
        shell = _StageShell(script, *initial, cwd=cwd, name=STAGES[2], assumed_files=assumed)
    return shell


def _may_assume_prebuilt(topology, role, shells, run):
    basename = posixpath.basename(topology)
    for shell in shells.values():
        if topology in shell.requested:
            return False
        for command in shell.commands:
            if topology in command.files or any(posixpath.basename(key) == basename for key in command.products):
                return False
            if command is run:
                return True
            if posixpath.basename(command.argv[0]) in {"rm", "cp", "mv"} and any(
                path(value, command.cwd) == topology for value in command.argv[1:] if not value.startswith("-")
            ):
                return False
            for target, product in command.outputs.items():
                if posixpath.basename(target) == basename or (
                    role != COMPLEX and product.kind.endswith(":topology") and product.role == role
                ):
                    return False
    return run is None


PARTICIPANTS = ("Complex", "Receptor", "Ligand")
BONDED = ("BOND", "ANGLE", "DIHED", "1-4 VDW", "1-4 EEL")


def _gb_tables(text: str, verbose: float) -> dict:
    sections = re.split(r"^\s*GENERALIZED BORN:\s*$", text, flags=re.I | re.M)
    if len(sections) != 2:
        raise ContractError("missing or repeated Generalized Born result section")
    headers = {name + ":": name for name in PARTICIPANTS}
    headers["Differences (Complex - Receptor - Ligand):"] = "Differences"
    tables = {}
    active = None
    for line in sections[1].splitlines():
        if line.strip() in headers:
            active = headers[line.strip()]
            if active in tables:
                raise ContractError(f"repeated GB {active} table")
            tables[active] = {}
        elif active:
            words = line.split()
            label = " ".join(words[:-3])
            if label not in (*DIFFERENCE_ROWS, *BONDED, "G gas", "G solv", "TOTAL"):
                continue
            numbers = [float(value.lower().replace("d", "e")) for value in words[-3:]]
            if (label in tables[active] or not all(math.isfinite(value) for value in numbers)
                    or min(numbers[1:]) < 0):
                raise ContractError(f"invalid {active} row: {label}")
            tables[active][label] = numbers
            if label == "DELTA TOTAL":
                break
    for name in PARTICIPANTS:
        if name not in tables:
            raise ContractError(f"missing GB {name} table")
    if "Differences" not in tables:
        raise ContractError("missing GB Differences table")
    detailed = verbose >= 2 or any(set(BONDED).intersection(rows) for rows in tables.values())
    labels = DIFFERENCE_ROWS + (BONDED if detailed else ())
    for name, rows in tables.items():
        for label in labels:
            key = label if name == "Differences" else label.removeprefix("DELTA ")
            if key not in rows:
                raise ContractError(f"missing {name} row: {key}")
    return tables


def differences_table(text: str) -> dict[str, list[float]]:
    return _gb_tables(text, 0)["Differences"]


def _check_sum(total: float, terms: list[float], label: str) -> None:
    rounding = 0.00005 * (1 + len(terms)) + 1e-8
    if not math.isclose(total, sum(terms), rel_tol=0, abs_tol=rounding):
        raise ContractError(f"inconsistent GB means: {label}")


def _check_tables(tables: dict) -> None:
    for name, rows in tables.items():
        means = {label.removeprefix("DELTA "): values[0] for label, values in rows.items()}
        gas = [means[label] for label in ("VDWAALS", "EEL", *BONDED) if label in means]
        _check_sum(means["G gas"], gas, f"{name} gas")
        _check_sum(means["G solv"], [means["EGB"], means["ESURF"]], f"{name} solvation")
        _check_sum(means["TOTAL"], [means["G gas"], means["G solv"]], f"{name} total")
    for label, values in tables["Differences"].items():
        key = label.removeprefix("DELTA ")
        complex_mean, receptor, ligand = (tables[name][key][0] for name in PARTICIPANTS)
        _check_sum(values[0], [complex_mean, -receptor, -ligand], f"Differences {label}")


def check_reference(rows: dict[str, list[float]], reference: dict, diagnostics=None) -> None:
    """Pass when the report agrees with one of the reference calculations (one per GB backend)."""
    tolerance = reference["tolerance"]
    misses = {}
    for backend, table in reference["tables"].items():
        if diagnostics is not None:
            diagnostics[backend] = {
                "max_mean_error": max(abs(rows[key][0] - table[key][0]) for key in DIFFERENCE_ROWS),
                "total_sd_error": abs(rows["DELTA TOTAL"][1] - table["DELTA TOTAL"][1]),
                "total_sem_error": abs(rows["DELTA TOTAL"][2] - table["DELTA TOTAL"][2]),
            }
        off = [
            label
            for label in DIFFERENCE_ROWS
            if abs(rows[label][0] - table[label][0]) > tolerance["average"]
        ]
        off += [
            f"DELTA TOTAL {stat}"
            for stat, column in (("std. dev.", 1), ("std. err.", 2))
            if abs(rows["DELTA TOTAL"][column] - table["DELTA TOTAL"][column]) > tolerance["delta_total_sd_sem"]
        ]
        misses[backend] = off
    closest = min(misses.values(), key=len)
    if closest:
        raise ContractError(f"energies disagree with the independent calculation: {', '.join(closest)}")


def check_results(
    text: str, reference: dict, files: dict[str, str] | None = None, diagnostics=None
) -> list[str]:
    errors = []
    delta = parse_delta_total(text)
    if delta is None:
        return ["FINAL_RESULTS_MMGBSA.dat:malformed or missing DELTA TOTAL"]
    if not -130 <= delta <= -100:
        errors.append("FINAL_RESULTS_MMGBSA.dat:delta total out of accepted range")
    try:
        echoed = "\n".join(
            line.lstrip()[1:] for line in text.splitlines() if line.lstrip().startswith("|")
        )
        groups = mmgbsa_parameters(echoed)
        verbose = number(groups.get("general", {}).get("verbose", 1))
        if verbose is None or verbose < 0 or not verbose.is_integer():
            raise ContractError("invalid result verbosity")
        frames = re.findall(
            r"Calculations\s+performed\s+using\s+(\S+)\s+complex\s+frames\.", text, re.I
        )
        if len(frames) != 1 or float(frames[0]) != 250:
            raise ContractError("result must report 250 complex frames")
        for label, expected in {"Receptor": RECEPTOR, "Ligand": LIGAND}.items():
            masks = re.findall(rf"^\|?\s*{label}\s+mask:\s*(.+)$", text, re.I | re.M)
            if len(masks) != 1 or mask_residues(masks[0]) != expected:
                raise ContractError(f"incorrect result {label.lower()} mask")
        trajectories = re.findall(r"^\|?\s*Initial mdcrd\(s\):[ \t]*(\S.*)$", text, re.I | re.M)
        if len(trajectories) != 1:
            raise ContractError("missing or repeated initial trajectory header")
        tables = _gb_tables(text, verbose)
        _check_tables(tables)
        check_reference(tables["Differences"], reference, diagnostics)
        if files and "submit_mmgbsa.sh" in files:
            shells, _ = _resolve_stages(tuple(files.get(name) for name in STAGES))
            shell = shells.get("submit_mmgbsa.sh")
            if shell is None:
                raise ContractError("MMGBSA workflow could not be resolved")
            calls = [
                command
                for command in shell.commands
                if posixpath.basename(command.argv[0]) == "MMPBSA.py"
            ]
            if len(calls) != 1:
                raise ContractError("must resolve one active MMPBSA.py calculation")
            flags = options(calls[0].argv)
            for label, option in {"Complex": "-cp", "Receptor": "-rp", "Ligand": "-lp"}.items():
                headers = re.findall(
                    rf"^\|?\s*{label}\s+topology\s+file:\s*(.+)$", text, re.I | re.M
                )
                if len(headers) != 1 or posixpath.basename(
                    headers[0].strip().strip("\"'")
                ) != posixpath.basename(flags.get(option, "")):
                    raise ContractError(
                        f"result {label.lower()} topology differs from command input"
                    )
    except (ContractError, ValueError, KeyError, IndexError) as error:
        errors.append(f"FINAL_RESULTS_MMGBSA.dat:{error}")
    return errors
