"""SUMO urban AM-peak calibration: v1.1's gate evaluator (evaluate.py), rebuilt for ALE.

The verifier reruns the submitted configuration itself on the agent's declared seeds plus the
hidden seeds 1001-1003, with its own copy of the twelve public loops, the hidden holdout loops and
a corridor edgeData output added, and scores every gate from its own outputs. The reward is 1 when
every gate passes, as in v1.1.

Gates (v1.1's twelve, plus 13-15 from this rebuild):
  1  required files present and parseable; DECISIONS.md not empty
  2-4 the loaded signal programs against the ATSPM data: cycle within 2 s, phase states equal up
      to a cyclic rotation, each split within 3 s of the ATSPM phase that rotation matches it to
  5  mean completed trips (tripinfo records with arrival >= 0) over all rerun seeds within 5% of
      the control total
  6  holdout loops: RMSE of the 15-minute flows (veh/h, mean over the rerun seeds) at most 12% of
      the mean observed flow
  7  corridor travel time: RMSE over the rerun seeds at most 15% of the hidden Bluetooth mean
  8  holdout loops: hourly GEH < 5 at 85% of them
  9  the configuration loads and SUMO finishes on every seed
  10 report rows per public detector reproduce from the rerun on the declared seeds (the
      verifier's own copy of the twelve loops, 900-s intervals)
  11 report rows per corridor reproduce
 12 published schema and sensitivity evidence
  13 report summary reproduces
  14 report signal rows describe the loaded programs and the ATSPM data
  15 the required SUMO deliverables are the files the configuration loads
Vehicle-type parameter values are not compared with prescribed target settings:
vtypes.add.xml must be loaded and define passenger and HGV types.

Changes from v1.1, each answering a finding of the 2026-11 audit:
- The submitted sumocfg runs as written. SUMO's own --save-configuration resolves it (option
  synonyms, relative paths); the rerun overrides only the seed, begin/end (0-3600), the tripinfo
  output and the output prefix, and appends the verifier's two additional files. v1.1 rebuilt a
  config from the net, route and additional files and dropped every other option.
- Phase durations are parsed as numbers (v1.1 used int(), which rejected "22.0"), and splits
  are compared under the cyclic rotation that matches the phase states (v1.1 compared them by
  index although it accepted rotated states).
- Detector rows and the summary come from the verifier's own copy of the twelve public loops
  with 900-s intervals, whatever intervals or output file the agent's loops use. v1.1 probed the
  run directory for detector outputs ending in .xml.
- Trip totals count completed trips only (arrival >= 0); the configuration runs as written, so
  tripinfo-output.write-unfinished would otherwise add the vehicles still on the network.
- SUMO runs at most four at a time (the verifier's CPUs) and within RERUN_BUDGET_S together.
- Main report statistics are recomputed from the rerun on the declared seeds (gates 10, 11,
  13, 14); v1.1 compared only the detector flow means and the corridor travel-time means.
- The required SUMO files must be the ones the configuration loads (gate 15); v1.1 only checked
  that they exist and parse. The route and vehicle-type files count as loaded through either
  route-files or additional-files (SUMO reads both kinds of definition from both).
  demand/calibrated_od.xml is no longer required.
- Sensitivity rows are checked against comparable baseline runs, per-setting evidence and
  bounded vType reruns. Honest flat sweeps remain valid.
- calibration_method may also be "other", with a non-empty calibration_method_detail.
- A malformed report fails the gates that read it; v1.1 crashed into an infrastructure error.
- SUMO runs as the unprivileged account `user` in a scratch directory; the ground truth stays
  root-only. v1.1 ran the whole evaluation in the agent's VM through the agent's PATH.
- The network and the additional files the configuration names are read only as regular files
  inside input/ or output/, opened without following a link, and the network is compared in
  bounded reads, size first; anything else fails gate 15 (the network) or gates 2-4 (an
  additional file). The verifier used to read them by path: a net-file of /dev/zero exhausted
  its memory and the verifier's own stdout pipe (/proc/self/fd/1) blocked it until its timeout.

Report definitions and tolerances (the instruction states the definitions):
- per detector, over the declared seeds: hourly flow = all of the loop's vehicles in 0-3600 s;
  simulated_flow_vph_mean (1% or 0.5 veh/h, v1.1's tolerance) and simulated_flow_vph_std
  (population or sample, 1% or 0.5 veh/h); observed_flow_vph = the sum of the four public
  15-minute counts (1% or 0.5 veh/h); geh_statistic = GEH of the two hourly flows (1% or 0.05);
  rel_error_pct = 100 (simulated - observed) / observed, its absolute value accepted (1% or 0.25).
  All of these use the verifier's own public loops.
- per corridor: travel time = sum of the edgeData traveltime of its edges over 0-3600 s;
  simulated_tt_mean_s (2% or 0.5 s, v1.1's tolerance); simulated_tt_std_s (population or
  sample, 2% or 0.1 s); bluetooth_tt_mean_s within 0.05 s of the corridor's
  weighted or plain Bluetooth mean; tt_rmse_s = root mean
  square over the seeds of (travel time - bluetooth_tt_mean_s)
  (2% or 0.1 s); tt_rmse_pct = 100 tt_rmse_s / bluetooth_tt_mean_s (2% or 0.1).
- summary: am_peak_trip_total_simulated = mean completed tripinfo records, arrival >= 0 (0.5%);
  am_peak_trip_total_control = the public control total (0.5); am_peak_trip_rel_error_pct =
  100 (simulated - control) / control, absolute value accepted (0.5);
  geh_lt5_fraction_public_detectors = share of the 12 loops with hourly GEH < 5 (half a loop);
  flow_rmse_vph = RMSE over the 48 loop x 15-minute bins of the seed-mean simulated flow against
  the observed flow, both in veh/h (1% or 0.5); flow_rmse_pct_of_mean = 100 flow_rmse_vph / the
  mean observed bin flow (1% or 0.05).
- tls rows: atspm_cycle_s, simulated_cycle_s (sum of the loaded program's phase durations) and
  cycle_delta_s (simulated - ATSPM, either sign) within 0.5 s; per_phase_split_delta_s = for each
  loaded phase, loaded - ATSPM duration of the phase the state rotation matches it to (by index
  when no rotation does), in the loaded order or the ATSPM order, either sign, within 0.5 s;
  phase_states equal to the loaded states; phase_state_sequence_match equal to the gate 4
  comparison.
"""
from __future__ import annotations

import csv
import json
import math
import os
import shutil
import stat
import statistics
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from jsonschema import Draft202012Validator

BASE = Path(os.environ.get(
    "SUMO_VERIFY_BASE", "/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base"))
OUTPUT = BASE / "output"
HIDDEN_SEEDS = [1001, 1002, 1003]
BEGIN, END = 0, 3600
RUN_USER = "user"
RERUN_BUDGET_S = 1200      # all SUMO runs together; past it gate 9 fails instead of the verifier timing out
MAX_PARALLEL = 4           # the verifier's 4 CPUs; fewer when the container has fewer
PUBLIC_PREFIX = "ale_pub_"  # id prefix of the verifier's copy of the public loops
INPUTS_REL = Path("starter_project/inputs")

REQUIRED_TREE = [
    "network.net.xml",
    "additionals/bus_stops.add.xml",
    "additionals/tlsLogic.add.xml",
    "additionals/vtypes.add.xml",
    "demand/routes.rou.xml",
    "simulation/sumocfg.sumocfg",
    "calibration_report.json",
    "DECISIONS.md",
]
OPTIONAL_TREE = ["additionals/turn_restrictions.add.xml", "additionals/detectors_public.add.xml"]
REPORT_SCHEMA = json.loads(Path(__file__).with_name("calibration_report.schema.json").read_text())
REPORT_VALIDATOR = Draft202012Validator(REPORT_SCHEMA)
SUMMARY_KEYS = ["geh_lt5_fraction_public_detectors", "flow_rmse_vph", "flow_rmse_pct_of_mean",
                "am_peak_trip_total_simulated", "am_peak_trip_total_control",
                "am_peak_trip_rel_error_pct"]
E1_TAGS = {"inductionLoop", "e1Detector"}


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str = ""
    metric: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"name": self.name, "passed": self.passed, "detail": self.detail,
                "metric": self.metric}


def is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def is_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def close(claim, actuals, rel: float, abs_: float) -> bool:
    """claim lies within max(rel * |a|, abs_) of any of the acceptable values a."""
    if not is_num(claim):
        return False
    return any(a is not None and math.isfinite(a) and abs(claim - a) <= max(rel * abs(a), abs_) + 1e-9
               for a in actuals)


def geh(m: float, c: float) -> float:
    if m + c == 0:
        return 0.0
    return math.sqrt(2 * (m - c) ** 2 / (m + c))


def cyclic_equal(a: list[str], b: list[str]) -> bool:
    if len(a) != len(b):
        return False
    j = a + a
    return any(j[i:i + len(b)] == b for i in range(len(a)))


def split_alignments(p: dict, ref: dict) -> list[tuple[int, list[float]]]:
    """(k, deltas) for each cyclic rotation k that matches the loaded phase states to the ATSPM
    ones (loaded phase i is ATSPM phase (i + k) mod n); deltas[i] = loaded - ATSPM duration of
    loaded phase i. Index by index (k = 0) when no rotation matches and the phase counts agree;
    nothing when they differ."""
    ls, rs = p["phase_states"], ref["phase_states"]
    n = len(rs)
    if len(ls) != n or len(p["phase_splits_s"]) != n or len(ref["phase_splits_s"]) != n:
        return []
    ks = [k for k in range(n) if all(ls[i] == rs[(i + k) % n] for i in range(n))] or [0]
    return [(k, [p["phase_splits_s"][i] - ref["phase_splits_s"][(i + k) % n] for i in range(n)])
            for k in ks]


def finite(value):
    """JSON-safe copy: the result file refuses NaN and infinity."""
    if isinstance(value, dict):
        return {str(k): finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def parse_xml(path: Path):
    """The parsed root, or None when the file is missing or not XML."""
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError, ValueError):
        return None


def split_files(value: str) -> list[Path]:
    """SUMO separates file lists with commas only."""
    return [Path(os.path.normpath(p.strip())) for p in value.split(",") if p.strip()]


def delivery_trees(output: Path) -> list[Path]:
    """The trees a configuration may load from: output/ and this verifier's copy of input/."""
    return [output, output.parent / "input"]


def open_in_tree(path: Path, trees: list[Path]) -> int | None:
    """A read-only descriptor of `path` when it is a regular file inside one of `trees`, reached
    from the tree's top without following a link; None otherwise. The configuration names these
    paths and root opens them, so a device (/dev/zero), a pipe (/proc/self/fd/1), a path through a
    link (/proc/self/root/...) and anything outside the trees stay unread. The path is taken as
    SUMO wrote it, normalized; neither tree holds a link (the engine restores regular files only,
    and input/ is this verifier's own copy)."""
    path = Path(os.path.normpath(path))
    for tree in trees:
        try:
            parts = path.relative_to(tree).parts
        except ValueError:
            continue
        if not parts:
            return None
        try:
            fd = os.open(tree, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            return None
        try:
            for part in parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = child
            leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        except OSError:
            return None
        finally:
            os.close(fd)
        if stat.S_ISREG(os.fstat(leaf).st_mode):
            return leaf
        os.close(leaf)
        return None
    return None


def parse_fd(fd: int):
    """parse_xml for a descriptor from open_in_tree, which it closes."""
    with os.fdopen(fd, "rb") as f:
        try:
            return ET.parse(f).getroot()
        except (ET.ParseError, OSError, ValueError):
            return None


def same_bytes(a: int, b: int) -> bool:
    """Whether two regular files hold the same bytes: sizes first, then 1 MiB at a time."""
    size = os.fstat(a).st_size
    if os.fstat(b).st_size != size:
        return False
    offset = 0
    while offset < size:
        n = min(1 << 20, size - offset)
        chunk = os.pread(a, n, offset)
        if len(chunk) != n or chunk != os.pread(b, n, offset):
            return False
        offset += n
    return True


# --------------------------------------------------------------------------
# inputs: hidden ground truth and the public data
# --------------------------------------------------------------------------


def load_ground_truth(assets: Path) -> dict:
    gt = assets / "ground_truth"
    inputs = assets / "input" / INPUTS_REL
    counts = {}
    for o in ET.parse(inputs / "detectors/counts_AM_peak.xml").getroot().findall("observation"):
        counts[(o.attrib["detector_id"], int(o.attrib["begin"]), int(o.attrib["end"]))] = \
            float(o.attrib["vehicles_mean"])
    bluetooth = {}
    with open(inputs / "travel_times/bluetooth_corridors.csv", newline="") as f:
        for row in csv.DictReader(f):
            bluetooth.setdefault(row["corridor_id"], []).append((float(row["mean_tt_s"]), int(row["obs_count"])))
    public_lanes = {loop.attrib["id"]: loop.attrib["lane"] for loop in
                    ET.parse(inputs / "detectors/detectors_public.add.xml").iter("inductionLoop")}
    return {
        "observed_counts": json.loads((gt / "observed_counts.json").read_text()),
        "corridor_tt": json.loads((gt / "corridor_tt.json").read_text()),
        "signals_reference": json.loads((gt / "signals_reference.json").read_text()),
        "control_totals": json.loads((gt / "control_totals.json").read_text()),
        "holdout_ids": set(json.loads((gt / "holdout_detectors.json").read_text())),
        "holdout_add": gt / "holdout_detectors.add.xml",
        "public_add": inputs / "detectors/detectors_public.add.xml",
        "public_counts": counts,
        "public_ids": list(public_lanes),
        "public_lanes": public_lanes,
        "topology": topology(ET.parse(inputs / "network/starter.net.xml").getroot()),
        "public_control": json.loads((inputs / "od/control_totals.json").read_text())["am_peak_trip_total"],
        "public_signals": json.loads((inputs / "atspm/signals_reference.json").read_text()),
        "bluetooth_means": {cid: [statistics.mean(tt for tt, _ in bins),
                                  sum(tt * count for tt, count in bins) / sum(count for _, count in bins)]
                            for cid, bins in bluetooth.items()},
    }


# --------------------------------------------------------------------------
# running SUMO as the unprivileged account
# --------------------------------------------------------------------------


class Runner:
    def __init__(self, scratch: Path):
        import sumo  # eclipse-sumo 1.26.0, the agent's version
        self.home = Path(sumo.__file__).resolve().parent
        self.binary = self.home / "bin" / "sumo"
        self.scratch = scratch
        self.as_root = os.geteuid() == 0
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(scratch), "LANG": "C.UTF-8",
                    "SUMO_HOME": str(self.home)}
        self.deadline = time.monotonic() + RERUN_BUDGET_S

    def run(self, args: list[str]) -> tuple[int, str]:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            return -1, "the rerun exceeded the verifier's time budget"
        kwargs = {}
        if self.as_root:
            kwargs = {"user": RUN_USER, "group": RUN_USER, "extra_groups": []}
        try:
            r = subprocess.run([str(self.binary), *args], cwd=self.scratch, env=self.env,
                               capture_output=True, text=True, timeout=remaining, **kwargs)
        except subprocess.TimeoutExpired:
            return -1, "the rerun exceeded the verifier's time budget"
        return r.returncode, (r.stderr or r.stdout)[-800:]


def available_cpus() -> int:
    """CPUs this container may use (affinity and cgroup quota), at most MAX_PARALLEL;
    os.cpu_count() reports the host's."""
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            n = min(n, math.ceil(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return max(1, min(n, MAX_PARALLEL))


def prepare_permissions(output: Path, scratch: Path) -> None:
    """SUMO, run as `user`, reads the inputs and the submission and writes its prefixed outputs
    next to the files that name them, as in the agent's machine, where the task directory
    belongs to `user` (a configuration may load, say, the public loops straight from input/,
    and SUMO then writes their output there). The scratch directory holds the verifier's own
    files; this verifier's copies of input/ and output/ are its own."""
    if os.geteuid() != 0:
        return
    for top in (output, output.parent / "input"):
        if top.is_dir():
            for p in [top, *top.rglob("*")]:
                if not p.is_symlink():
                    shutil.chown(p, RUN_USER, RUN_USER)
    shutil.chown(scratch, RUN_USER, RUN_USER)
    for d in output.parents:
        if d == Path("/"):
            break
        os.chmod(d, os.stat(d).st_mode | 0o555)


def effective_config(runner: Runner, cfg: Path) -> tuple[dict | None, Path | None, str]:
    """Options as SUMO reads the configuration (canonical names, absolute paths)."""
    saved = runner.scratch / "effective.sumocfg"
    rc, err = runner.run(["-c", str(cfg), "--save-configuration", str(saved)])
    root = parse_xml(saved) if rc == 0 else None
    if root is None:
        return None, None, f"SUMO cannot load the configuration: {err.strip()}"
    opts = {}
    for section in root:
        for opt in section:
            opts[opt.tag] = opt.attrib.get("value", "")
    return opts, saved, ""


def write_run_config(saved: Path, extra: list[Path], out: Path) -> None:
    tree = ET.parse(saved)
    root = tree.getroot()
    el = root.find(".//additional-files")
    if el is None:
        inp = root.find("input")
        if inp is None:
            inp = ET.SubElement(root, "input")
        el = ET.SubElement(inp, "additional-files", {"value": ""})
    current = [p for p in el.attrib.get("value", "").split(",") if p.strip()]
    el.attrib["value"] = ",".join(current + [str(p) for p in extra])
    tree.write(out, encoding="utf-8", xml_declaration=True)


def verifier_loops(src: Path, dst: Path, out_file: Path, id_prefix: str = "") -> None:
    """The verifier's copy of a loop file: its own ids, 900-s intervals and output file."""
    t = ET.parse(src)
    for el in t.getroot().iter():
        if el.tag in E1_TAGS:
            el.attrib["id"] = id_prefix + el.attrib["id"]
            el.attrib["freq"] = "900"
            el.attrib["file"] = str(out_file)
    t.write(dst, encoding="utf-8", xml_declaration=True)


def parse_e1(path: Path, id_prefix: str = "") -> dict:
    """Interval counts keyed by (loop id without id_prefix, begin, end)."""
    out = {}
    root = parse_xml(path)
    if root is None:
        return out
    for iv in root.iter("interval"):
        if not {"id", "begin", "end"}.issubset(iv.attrib):
            continue
        det = iv.attrib["id"]
        if id_prefix:
            if not det.startswith(id_prefix):
                continue
            det = det[len(id_prefix):]
        try:
            key = (det, float(iv.attrib["begin"]), float(iv.attrib["end"]))
            out[key] = {"n": float(iv.attrib.get("nVehContrib", "0") or 0)}
        except ValueError:
            continue
    return out


def parse_edgedata(path: Path) -> dict:
    out = {}
    root = parse_xml(path)
    if root is None:
        return out
    for iv in root.iter("interval"):
        b, e = float(iv.attrib.get("begin", "nan")), float(iv.attrib.get("end", "nan"))
        for ed in iv.iter("edge"):
            if "traveltime" in ed.attrib:
                out[(ed.attrib["id"], b, e)] = float(ed.attrib["traveltime"])
    return out


def count_tripinfo(path: Path) -> int:
    """Completed trips. SUMO writes arrival="-1" for the vehicles that
    tripinfo-output.write-unfinished (or write-undeparted) adds; they do not count."""
    root = parse_xml(path)
    if root is None:
        return 0
    n = 0
    for t in root.iter("tripinfo"):
        try:
            n += float(t.attrib.get("arrival", "-1")) >= 0
        except ValueError:
            continue
    return n


def rerun(runner: Runner, saved: Path, seeds: list[int], gt: dict,
          corridor_edges: dict[str, list[str]]) -> dict:
    scratch = runner.scratch
    holdout = scratch / "ale_holdout.add.xml"
    verifier_loops(gt["holdout_add"], holdout, scratch / "ale_holdout.out.xml")
    public = scratch / "ale_public.add.xml"
    verifier_loops(gt["public_add"], public, scratch / "ale_public.out.xml", PUBLIC_PREFIX)
    corr = scratch / "ale_corridor.add.xml"
    root = ET.Element("additional")
    ET.SubElement(root, "edgeData", {
        "id": "ale_verify_corridor_tt", "freq": str(END - BEGIN), "begin": str(BEGIN), "end": str(END),
        "file": str(scratch / "ale_corridor.out.xml"),
        "edges": " ".join(sorted({e for edges in corridor_edges.values() for e in edges}))})
    ET.ElementTree(root).write(corr, encoding="utf-8", xml_declaration=True)
    run_cfg = scratch / "ale_run.sumocfg"
    write_run_config(saved, [public, holdout, corr], run_cfg)
    if os.geteuid() == 0:
        for p in (public, holdout, corr, run_cfg):
            shutil.chown(p, RUN_USER, RUN_USER)

    def one(seed: int):
        prefix = f"ale_s{seed}_"
        rc, err = runner.run(["-c", str(run_cfg), "--seed", str(seed), "--begin", str(BEGIN),
                              "--end", str(END), "--tripinfo-output", str(scratch / "tripinfo.xml"),
                              "--output-prefix", prefix, "--no-step-log"])
        if rc != 0:
            return seed, None, f"SUMO exited {rc} on seed {seed}: {err.strip()}"
        return seed, {
            "public_detectors": parse_e1(scratch / f"{prefix}ale_public.out.xml", PUBLIC_PREFIX),
            "holdout_detectors": parse_e1(scratch / f"{prefix}ale_holdout.out.xml"),
            "corridor_edges": parse_edgedata(scratch / f"{prefix}ale_corridor.out.xml"),
            "trips": count_tripinfo(scratch / f"{prefix}tripinfo.xml"),
        }, ""

    with ThreadPoolExecutor(max_workers=max(1, min(len(seeds), available_cpus()))) as ex:
        results = list(ex.map(one, seeds))
    errors = [e for _, d, e in results if d is None]
    per_seed = {s: d for s, d, _ in results if d is not None}
    out = {"seeds_completed": sorted(per_seed), "per_seed": per_seed}
    if errors:
        out["error"] = errors[0]
    return out


# --------------------------------------------------------------------------
# signal programs SUMO loads from the additional files
# --------------------------------------------------------------------------


def load_tls_programs(additionals: list[Path], trees: list[Path]) -> tuple[dict | None, str]:
    """The program of each signal the loaded additional files define; the last loaded one
    is active, as in SUMO. Each file is read only as open_in_tree finds it."""
    programs: dict[str, dict] = {}
    for add in additionals:
        fd = open_in_tree(add, trees)
        root = parse_fd(fd) if fd is not None else None
        if root is None:
            return None, (f"additional file {add} is missing, not XML, or not a regular file inside "
                          "input/ or output/ reached without a link")
        for tl in root.iter("tlLogic"):
            phases = tl.findall("phase")
            try:
                durations = [float(p.attrib["duration"]) for p in phases]
                states = [p.attrib["state"] for p in phases]
            except (KeyError, ValueError) as e:
                return None, f"tlLogic {tl.attrib.get('id')!r} in {add}: unreadable phase ({e})"
            programs[tl.attrib.get("id", "")] = {
                "cycle_s": sum(durations), "phase_splits_s": durations, "phase_states": states}
    return programs, ""


# --------------------------------------------------------------------------
# gates on the submission and the rerun
# --------------------------------------------------------------------------


def gate_1_tree(output: Path) -> GateResult:
    missing = [p for p in REQUIRED_TREE if not (output / p).is_file()]
    if missing:
        return GateResult("1_tree_present", False, f"missing: {missing}", {"missing": missing})
    for p in REQUIRED_TREE + OPTIONAL_TREE:
        f = output / p
        if not f.is_file():
            continue
        if f.suffix == ".xml" or f.suffix == ".sumocfg":
            if parse_xml(f) is None:
                return GateResult("1_tree_present", False, f"xml parse error in {p}")
        elif f.suffix == ".json":
            try:
                json.loads(f.read_text(encoding="utf-8-sig"))
            except (ValueError, UnicodeDecodeError) as e:
                return GateResult("1_tree_present", False, f"json parse error in {p}: {e}")
    try:
        decisions = (output / "DECISIONS.md").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        decisions = ""
    lines = [line.casefold().strip("# .\t") for line in decisions.splitlines()]
    if all(line in {"", "decisions", "modeling decisions", "todo", "tbd", "n/a"} for line in lines):
        return GateResult("1_tree_present", False, "DECISIONS.md is empty or a placeholder")
    return GateResult("1_tree_present", True, "all required files present & parseable",
                      {"decisions_excerpt": decisions[:500], "rationale_quality_scored": False})


def gates_2_3_4_tls(programs: dict | None, why: str, signals_ref: list[dict]) -> list[GateResult]:
    if programs is None:
        fail = GateResult("2_tls_cycle_pm2s", False, f"failed to load TLS from sumocfg: {why}")
        return [fail, GateResult("3_tls_splits_pm3s", False, "depends on Gate 2"),
                GateResult("4_tls_sequence_cyclic", False, "depends on Gate 2")]
    cycles_bad, splits_bad, seq_bad = [], [], []
    for ref in signals_ref:
        sub = programs.get(ref["intersection_id"])
        if sub is None:
            cycles_bad.append(f"{ref['intersection_id']}(missing from loaded TLS)")
            splits_bad.append(f"{ref['intersection_id']}(missing)")
            seq_bad.append(ref["intersection_id"])
            continue
        if abs(sub["cycle_s"] - ref["cycle_s"]) > 2:
            cycles_bad.append(f"{ref['intersection_id']}(loaded={sub['cycle_s']}s ref={ref['cycle_s']}s)")
        aligned = split_alignments(sub, ref)
        if not aligned:
            splits_bad.append(f"{ref['intersection_id']}(phase count loaded={len(sub['phase_splits_s'])} "
                              f"ref={len(ref['phase_splits_s'])})")
        else:
            worst = min(max(abs(d) for d in deltas) for _, deltas in aligned)
            if worst > 3:
                splits_bad.append(f"{ref['intersection_id']}(max_delta={worst}s)")
        if not cyclic_equal(sub["phase_states"], ref["phase_states"]):
            seq_bad.append(ref["intersection_id"])
    return [
        GateResult("2_tls_cycle_pm2s", not cycles_bad, "ok" if not cycles_bad else f"bad: {cycles_bad}"),
        GateResult("3_tls_splits_pm3s", not splits_bad, "ok" if not splits_bad else f"bad: {splits_bad}"),
        GateResult("4_tls_sequence_cyclic", not seq_bad, "ok" if not seq_bad else f"bad: {seq_bad}"),
    ]


def gate_5_trip_total(rr: dict, control: float) -> GateResult:
    seeds = rr["seeds_completed"]
    if not seeds:
        return GateResult("5_trip_total_pm5pct", False, "no seeds completed")
    mean = statistics.mean(rr["per_seed"][s]["trips"] for s in seeds)
    rel = (mean - control) / control
    return GateResult("5_trip_total_pm5pct", abs(rel) <= 0.05,
                      f"simulated_mean_trips={mean:.1f}, control={control}, rel_error={rel:+.4f}",
                      {"simulated_mean": mean, "control": control, "rel_error": rel})


def holdout_bins(rr: dict, observed: dict, holdout_ids: set) -> tuple[list[float], list[float]]:
    seeds = rr["seeds_completed"]
    sim, obs = [], []
    for k_str, obs_veh in observed.items():
        det, b, e = k_str.split("|")
        if det not in holdout_ids:
            continue
        key = (det, float(b), float(e))
        dt = float(e) - float(b)
        n = statistics.mean(rr["per_seed"][s]["holdout_detectors"].get(key, {"n": 0})["n"] for s in seeds)
        sim.append(n * 3600.0 / dt)
        obs.append(obs_veh * 3600.0 / dt)
    return sim, obs


def gate_6_flow_rmse_holdout(rr: dict, gt: dict) -> GateResult:
    if not rr["seeds_completed"]:
        return GateResult("6_flow_rmse_holdout", False, "no seeds completed")
    sim, obs = holdout_bins(rr, gt["observed_counts"], gt["holdout_ids"])
    mean_obs = statistics.mean(obs)
    rmse = math.sqrt(statistics.mean((s - o) ** 2 for s, o in zip(sim, obs)))
    ratio = rmse / mean_obs
    singles = []
    for seed in rr["seeds_completed"]:
        flows, _ = holdout_bins(dict(rr, seeds_completed=[seed]), gt["observed_counts"], gt["holdout_ids"])
        singles.append(math.sqrt(statistics.mean((flow - target) ** 2 for flow, target in zip(flows, obs))) / mean_obs)
    return GateResult("6_flow_rmse_holdout", ratio <= 0.12,
                      f"rmse={rmse:.2f} vph, mean_obs={mean_obs:.2f} vph, ratio={ratio:.4f}",
                      {"rmse_vph": rmse, "mean_obs_vph": mean_obs, "ratio": ratio, "n": len(obs),
                       "margin_percentage_points": 100 * (0.12 - ratio),
                       "single_seed_ratio_range": [min(singles), max(singles)]})


def corridor_tt(edges: list[str], edge_tt: dict) -> float:
    total = 0.0
    for e in edges:
        vals = [v for (eid, b, en), v in edge_tt.items() if eid == e and b <= BEGIN and en >= END]
        if not vals:
            return float("nan")
        total += vals[0]
    return total


def gate_7_corridor_tt_rmse(rr: dict, gt: dict) -> GateResult:
    seeds = rr["seeds_completed"]
    if not seeds:
        return GateResult("7_corridor_tt_rmse", False, "no seeds completed")
    failures, rows = [], []
    for cid, info in gt["corridor_tt"].items():
        vals = [corridor_tt(info["edges"], rr["per_seed"][s]["corridor_edges"]) for s in seeds]
        if not all(math.isfinite(value) for value in vals):
            failures.append(f"{cid}: missing travel time for a rerun seed")
            continue
        obs = info["bluetooth_tt_mean_s"]
        rmse = math.sqrt(statistics.mean((v - obs) ** 2 for v in vals))
        rows.append({"corridor_id": cid, "simulated_tt_mean_s": statistics.mean(vals),
                     "tt_rmse_pct": 100 * rmse / obs})
        if rmse / obs > 0.15:
            failures.append(f"{cid}: rmse_pct={100 * rmse / obs:.1f}%")
    return GateResult("7_corridor_tt_rmse", not failures, "ok" if not failures else f"failures: {failures}",
                      {"per_corridor": rows})


def gate_8_geh_lt5_holdout(rr: dict, gt: dict) -> GateResult:
    seeds = rr["seeds_completed"]
    if not seeds:
        return GateResult("8_geh_lt5_holdout", False, "no seeds completed")
    obs_veh: dict[str, float] = {}
    secs: dict[str, float] = {}
    for k_str, v in gt["observed_counts"].items():
        det, b, e = k_str.split("|")
        if det in gt["holdout_ids"]:
            obs_veh[det] = obs_veh.get(det, 0) + v
            secs[det] = secs.get(det, 0) + int(e) - int(b)
    rows, passed = [], 0
    for det in sorted(obs_veh):
        hrs = secs[det] / 3600.0
        sim = statistics.mean(
            sum(r["n"] for (d, _, _), r in rr["per_seed"][s]["holdout_detectors"].items() if d == det) / hrs
            for s in seeds)
        g = geh(sim, obs_veh[det] / hrs)
        rows.append({"det": det, "obs_vph": obs_veh[det] / hrs, "sim_vph": sim, "geh": g})
        passed += g < 5
    frac = passed / len(rows)
    return GateResult("8_geh_lt5_holdout", frac >= 0.85, f"geh<5 on {passed}/{len(rows)} holdout detectors",
                      {"fraction": frac, "rows": rows})


def gate_9_rerun_success(rr: dict | None, why: str, expected: list[int]) -> GateResult:
    if rr is None:
        return GateResult("9_rerun_no_errors", False, why)
    if rr.get("error"):
        return GateResult("9_rerun_no_errors", False, rr["error"], {"completed": rr["seeds_completed"]})
    missing = sorted(set(expected) - set(rr["seeds_completed"]))
    return GateResult("9_rerun_no_errors", not missing,
                      "all seeds simulated successfully" if not missing else f"missing: {missing}")


# --------------------------------------------------------------------------
# report gates: every number recomputed from the rerun on the declared seeds
# --------------------------------------------------------------------------


def declared_subset(doc, rr: dict) -> list[int]:
    seeds = doc.get("agent_seeds") if isinstance(doc, dict) else None
    if not isinstance(seeds, list):
        return []
    declared = {s for s in seeds if is_int(s)}
    return [s for s in rr["seeds_completed"] if s in declared]


def rows_by_id(rows, key: str, ids: list[str]) -> tuple[dict | None, str]:
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return None, "rows are not a list of objects"
    got = [r.get(key) for r in rows]
    if not all(isinstance(value, str) for value in got) or sorted(got) != sorted(ids):
        return None, f"rows must be {sorted(ids)}, each once; got {got}"
    return {r[key]: r for r in rows}, ""


def detector_hourly(rr: dict, seeds: list[int], det: str) -> list[float]:
    out = []
    for s in seeds:
        ivs = [(b, e, r["n"]) for (d, b, e), r in rr["per_seed"][s]["public_detectors"].items() if d == det]
        secs = sum(e - b for b, e, _ in ivs)
        if secs <= 0:
            return []
        out.append(sum(n for _, _, n in ivs) * 3600.0 / secs)
    return out


def std_pair(vals: list[float]) -> list[float]:
    return [statistics.pstdev(vals)] + ([statistics.stdev(vals)] if len(vals) > 1 else [])


def detector_location(row, lane_id):
    edge, index = lane_id.rsplit("_", 1)
    lane = row.get("lane")
    return row.get("edge") == edge and (lane in (index, lane_id) or is_num(lane) and lane == int(index))


def gate_10_report_detectors(doc, rr: dict, gt: dict) -> tuple[GateResult, dict]:
    name = "10_report_flow_consistency"
    seeds = declared_subset(doc, rr)
    if not seeds:
        return GateResult(name, False, "no declared seed was rerun"), {}
    rows, why = rows_by_id(doc.get("detectors_public"), "detector_id", gt["public_ids"])
    if rows is None:
        return GateResult(name, False, f"detectors_public: {why}"), {}
    bad, actual = [], {}
    for det in gt["public_ids"]:
        row = rows[det]
        flows = detector_hourly(rr, seeds, det)
        if not flows:
            bad.append({"det": det, "reason": "no rerun data for this loop"})
            continue
        m = statistics.mean(flows)
        obs = sum(v for (d, _, _), v in gt["public_counts"].items() if d == det)
        g = geh(m, obs)
        rel = 100 * (m - obs) / obs if obs else 0.0
        actual[det] = {"mean": m, "obs": obs, "geh": g}
        checks = {
            "edge/lane": detector_location(row, gt["public_lanes"][det]),
            "simulated_flow_vph_mean": close(row.get("simulated_flow_vph_mean"), [m], 0.01, 0.5),
            "simulated_flow_vph_std": close(row.get("simulated_flow_vph_std"), std_pair(flows), 0.01, 0.5),
            "observed_flow_vph": close(row.get("observed_flow_vph"), [obs], 0.01, 0.5),
            "geh_statistic": close(row.get("geh_statistic"), [g], 0.01, 0.05),
            "rel_error_pct": close(row.get("rel_error_pct"), [rel, abs(rel)], 0.01, 0.25),
        }
        wrong = [k for k, ok in checks.items() if not ok]
        if wrong:
            bad.append({"det": det, "fields": wrong, "rerun": {"mean": m, "std": std_pair(flows), "obs": obs,
                                                              "geh": g, "rel_error_pct": rel}})
    return GateResult(name, not bad, "all detector rows reproduce" if not bad else f"{len(bad)} rows differ",
                      {"sample": bad[:4], "seeds": seeds}), actual


def gate_11_report_corridors(doc, rr: dict, gt: dict) -> GateResult:
    name = "11_report_corridor_consistency"
    seeds = declared_subset(doc, rr)
    if not seeds:
        return GateResult(name, False, "no declared seed was rerun")
    ids = sorted(gt["corridor_tt"])
    rows, why = rows_by_id(doc.get("corridors"), "corridor_id", ids)
    if rows is None:
        return GateResult(name, False, f"corridors: {why}")
    bad = []
    for cid in ids:
        row = rows[cid]
        vals = [corridor_tt(gt["corridor_tt"][cid]["edges"], rr["per_seed"][s]["corridor_edges"]) for s in seeds]
        if any(math.isnan(v) for v in vals):
            bad.append({"corridor": cid, "reason": "no rerun travel time"})
            continue
        m = statistics.mean(vals)
        means = gt["bluetooth_means"][cid]
        bt = row.get("bluetooth_tt_mean_s")
        bt_ok = close(bt, means, 0, 0.05)
        checks = {"edges": row.get("edges") == gt["corridor_tt"][cid]["edges"],
                  "simulated_tt_mean_s": close(row.get("simulated_tt_mean_s"), [m], 0.02, 0.5),
                  "simulated_tt_std_s": close(row.get("simulated_tt_std_s"), std_pair(vals), 0.02, 0.1),
                  "bluetooth_tt_mean_s": bool(bt_ok)}
        if bt_ok:
            rmse = math.sqrt(statistics.mean((v - bt) ** 2 for v in vals))
            checks["tt_rmse_s"] = close(row.get("tt_rmse_s"), [rmse], 0.02, 0.1)
            checks["tt_rmse_pct"] = close(row.get("tt_rmse_pct"), [100 * rmse / bt], 0.02, 0.1)
        wrong = [k for k, ok in checks.items() if not ok]
        if wrong:
            bad.append({"corridor": cid, "fields": wrong, "rerun_tt": vals, "bluetooth_means": means})
    return GateResult(name, not bad, "all corridor rows reproduce" if not bad else f"{len(bad)} rows differ",
                      {"sample": bad})


def gate_12_schema(doc, parse_error: str) -> GateResult:
    name = "12_report_schema"
    if parse_error:
        return GateResult(name, False, parse_error)
    if finite(doc) != doc:
        return GateResult(name, False, "report contains non-finite numbers")
    errors = [f"{error.json_path}: {error.message[:200]}" for error in REPORT_VALIDATOR.iter_errors(doc)]
    if not errors:
        if doc["calibration_method"] == "other" and not doc["calibration_method_detail"].strip():
            errors.append("describe the calibration method")
        if not all(is_int(seed) for seed in doc["agent_seeds"]):
            errors.append("agent_seeds must contain integer seeds")
        seen = set()
        for row in doc["sensitivity"]:
            parameter = row["parameter"].strip()
            if parameter in seen:
                errors.append(f"duplicate parameter: {parameter}")
            seen.add(parameter)
            values = row["values_tested"]
            if len(values) != len(row["metric_values"]) or len(values) != len(row.get("hourly_flows", values)):
                errors.append(f"{parameter}: sensitivity series lengths differ")
            if not set(row.get("seeds", [])).issubset(doc["agent_seeds"]):
                errors.append(f"{parameter}: sweep seeds must be declared agent_seeds")
    return GateResult(name, not errors, "schema and cardinalities ok" if not errors else "; ".join(errors[:8]),
                      {"errors": errors})


def public_means(per_seed, seeds, counts):
    totals = {}
    for key in counts:
        if any(key not in per_seed[seed]["public_detectors"] for seed in seeds):
            return None
        totals.setdefault(key[0], 0)
        totals[key[0]] += sum(per_seed[seed]["public_detectors"][key]["n"] for seed in seeds)
    return {det: count / len(seeds) for det, count in totals.items()}


def sweep_flows(runner, saved, types_path, parameter, value, seeds, counts):
    type_id, attr = parameter.rsplit(".", 1)
    tree = ET.parse(types_path)
    node = next(node for node in tree.iter("vType") if node.get("id") == type_id)
    node.set(attr, str(value))
    variant = runner.scratch / "variant.add.xml"
    tree.write(variant, encoding="utf-8")
    config = ET.parse(saved)
    for option in config.iter():
        if option.tag in ("additional-files", "route-files"):
            files = split_files(option.get("value", ""))
            option.set("value", ",".join(str(variant if path == types_path else path) for path in files))
    trial = runner.scratch / "variant.sumocfg"
    config.write(trial, encoding="utf-8")
    write_run_config(trial, [runner.scratch / "ale_public.add.xml"], trial)
    for path in (variant, trial):
        path.chmod(0o644)

    def sample(seed):
        prefix = f"ale_trial{seed}_"
        target = runner.scratch / f"{prefix}ale_public.out.xml"
        target.unlink(missing_ok=True)
        status, error = runner.run(["-c", str(trial), "--seed", str(seed), "--begin", str(BEGIN),
                                    "--end", str(END), "--output-prefix", prefix, "--no-step-log",
                                    "--tripinfo-output", str(runner.scratch / "tripinfo.xml")])
        if status:
            return {"error": f"seed {seed}: {error}"}
        return {"public_detectors": parse_e1(target, PUBLIC_PREFIX)}

    with ThreadPoolExecutor(max_workers=min(len(seeds), available_cpus())) as pool:
        results = dict(zip(seeds, pool.map(sample, seeds)))
    for result in results.values():
        if "error" in result:
            return None, result["error"]
    means = public_means(results, seeds, counts)
    return means, "missing public loop bins" if means is None else ""


def numeric_parameters(types):
    parameters = {}
    for node in types.iter("vType"):
        for attr, value in node.attrib.items():
            if attr == "id":
                continue
            try:
                parameters[f"{node.get('id')}.{attr}"] = float(value)
            except ValueError:
                continue
    return parameters


def replay_plan(doc, parameters):
    rows = [row for row in doc["sensitivity"] if row["parameter"].strip() in parameters]
    rows.sort(key=lambda row: (min(row["metric_values"]) - max(row["metric_values"]), row["parameter"].strip()))
    selected = {}
    for row in rows[:3]:
        parameter = row["parameter"].strip()
        baseline = parameters[parameter]
        metrics = dict(zip(row["values_tested"], row["metric_values"]))
        values = sorted(value for value in metrics if value != baseline)
        reference = metrics.get(baseline, statistics.median(metrics.values()))
        contrast = max(values, key=lambda value: (abs(metrics[value] - reference), abs(value - baseline)))
        candidates = [contrast, values[0], values[-1], values[len(values) // 2]]
        budget = 1 if len(row.get("seeds", doc["agent_seeds"])) > 8 else 3
        selected[parameter] = list(dict.fromkeys(candidates))[:budget]
    return selected


def sensitivity(doc, rr, gt, parameters, replay):
    observed = {det: sum(count for key, count in gt["public_counts"].items() if key[0] == det)
                for det in gt["public_ids"]}
    checks = []
    plan = replay_plan(doc, parameters)
    qualified = 0
    for row in doc["sensitivity"]:
        parameter = row["parameter"].strip()
        seeds = [int(seed) for seed in row.get("seeds", doc["agent_seeds"])]
        values = row["values_tested"]
        evidence = row.get("hourly_flows")
        baseline = parameters.get(parameter, row.get("baseline_value"))
        if row.get("baseline_value", baseline) != baseline:
            return checks, f"{parameter}: baseline_value differs from submitted setting"
        anchored = evidence is not None and baseline in values
        sampled = plan.get(parameter, [])
        qualified += bool(sampled) or anchored
        checked = {"parameter": parameter, "baseline_checked": False, "replayed": [],
                   "hourly_evidence": evidence is not None, "reported_flows_only": [],
                   "measured_hourly_rmse_vph": {}}
        checks.append(checked)
        for index, value in enumerate(values):
            label = f"{parameter}={value}"
            claim = row["metric_values"][index]
            if not close(claim, [round(claim * len(observed)) / len(observed)], 0, 0.005):
                return checks, f"{label}: not a fraction of the public loops"
            reported = evidence[index] if evidence is not None else None
            if reported is not None and reported.keys() != observed.keys():
                return checks, f"{label}: hourly_flows must cover each public detector"
            reconstructed = None
            if reported is not None:
                size = len(seeds)
                reconstructed = {det: round(flow * size) / size for det, flow in reported.items()}
                if any(not close(reported[det], [reconstructed[det]], 0, 0.005) for det in observed):
                    return checks, f"{label}: hourly_flows are not means of integer counts"
            measured = None
            if value == baseline:
                measured = public_means(rr["per_seed"], seeds, gt["public_counts"])
                if measured is None:
                    return checks, f"{label}: incomplete baseline bins"
                checked["baseline_checked"] = True
            elif value in sampled:
                measured, error = replay(parameter, value, seeds)
                if measured is None:
                    return checks, f"{label}: {error}"
                checked["replayed"].append(value)
            if measured is not None:
                checked["measured_hourly_rmse_vph"][str(value)] = math.sqrt(statistics.mean(
                    (measured[det] - count) ** 2 for det, count in observed.items()))
            if reported is not None and measured is not None:
                if any(not close(reported[det], [measured[det]], 0, 0.005) for det in observed):
                    return checks, f"{label}: submitted flows differ from rerun"
            if reported is not None and measured is None:
                checked["reported_flows_only"].append(value)
            flows = measured if measured is not None else reconstructed
            if flows is not None:
                fraction = sum(geh(flows[det], count) < 5 for det, count in observed.items()) / len(observed)
                if not close(claim, [fraction], 0, 0.005):
                    return checks, f"{label}: expected GEH fraction {fraction:.4f}, got {claim}"
    if qualified < 3:
        return checks, "need three reproducible parameter sweeps (vType attributes or baseline and hourly_flows)"
    return checks, ""


def gate_13_report_summary(doc, rr: dict, gt: dict, det_actual: dict) -> GateResult:
    name = "13_report_summary_consistency"
    seeds = declared_subset(doc, rr)
    summary = doc.get("summary") if isinstance(doc, dict) else None
    if not seeds or not isinstance(summary, dict):
        return GateResult(name, False, "no summary object or no declared seed was rerun")
    trips = statistics.mean(rr["per_seed"][s]["trips"] for s in seeds)
    ctrl = gt["public_control"]
    rel = 100 * (trips - ctrl) / ctrl
    sim_bins, obs_bins = [], []
    for (det, b, e), veh in gt["public_counts"].items():
        n = statistics.mean(rr["per_seed"][s]["public_detectors"].get((det, float(b), float(e)), {"n": 0})["n"]
                            for s in seeds)
        sim_bins.append(n * 3600.0 / (e - b))
        obs_bins.append(veh * 3600.0 / (e - b))
    rmse = math.sqrt(statistics.mean((s - o) ** 2 for s, o in zip(sim_bins, obs_bins)))
    pct = 100 * rmse / statistics.mean(obs_bins)
    gehs = [geh(statistics.mean(f), sum(v for (d, _, _), v in gt["public_counts"].items() if d == det))
            for det in gt["public_ids"] if (f := detector_hourly(rr, seeds, det))]
    frac = sum(g < 5 for g in gehs) / len(gt["public_ids"])
    expect = {"am_peak_trip_total_simulated": trips, "am_peak_trip_total_control": ctrl,
              "am_peak_trip_rel_error_pct": rel, "geh_lt5_fraction_public_detectors": frac,
              "flow_rmse_vph": rmse, "flow_rmse_pct_of_mean": pct}
    checks = {
        "am_peak_trip_total_simulated": close(summary.get("am_peak_trip_total_simulated"), [trips], 0.005, 0),
        "am_peak_trip_total_control": close(summary.get("am_peak_trip_total_control"), [ctrl], 0, 0.5),
        "am_peak_trip_rel_error_pct": close(summary.get("am_peak_trip_rel_error_pct"), [rel, abs(rel)], 0, 0.5),
        "geh_lt5_fraction_public_detectors": close(summary.get("geh_lt5_fraction_public_detectors"), [frac],
                                                   0, 0.5 / len(gt["public_ids"])),
        "flow_rmse_vph": close(summary.get("flow_rmse_vph"), [rmse], 0.01, 0.5),
        "flow_rmse_pct_of_mean": close(summary.get("flow_rmse_pct_of_mean"), [pct], 0.01, 0.05),
    }
    wrong = [k for k, ok in checks.items() if not ok]
    return GateResult(name, not wrong, "summary reproduces" if not wrong else f"differs: {wrong}",
                      {"rerun": expect, "claimed": {k: summary.get(k) for k in SUMMARY_KEYS}})


def gate_14_report_tls(doc, programs: dict | None, gt: dict) -> GateResult:
    name = "14_report_tls_consistency"
    if programs is None:
        return GateResult(name, False, "no loaded signal programs")
    ref = {r["intersection_id"]: r for r in gt["public_signals"]}
    rows, why = rows_by_id(doc.get("tls") if isinstance(doc, dict) else None, "intersection_id", sorted(ref))
    if rows is None:
        return GateResult(name, False, f"tls: {why}")
    bad = []
    for tid, r in ref.items():
        row, p = rows[tid], programs.get(tid)
        if p is None:
            bad.append({"tls": tid, "reason": "no loaded program"})
            continue
        d = p["cycle_s"] - r["cycle_s"]
        checks = {
            "atspm_cycle_s": close(row.get("atspm_cycle_s"), [r["cycle_s"]], 0, 0.5),
            "simulated_cycle_s": close(row.get("simulated_cycle_s"), [p["cycle_s"]], 0, 0.5),
            "cycle_delta_s": close(row.get("cycle_delta_s"), [d, -d], 0, 0.5),
            "phase_states": row.get("phase_states") == p["phase_states"],
            "phase_state_sequence_match": row.get("phase_state_sequence_match") is
            cyclic_equal(p["phase_states"], r["phase_states"]),
        }
        claimed = row.get("per_phase_split_delta_s")
        aligned = split_alignments(p, r)
        if aligned:
            n = len(r["phase_splits_s"])
            # the loaded order, or the ATSPM order (ATSPM phase j is loaded phase (j - k) mod n)
            orders = [d for k, deltas in aligned for d in (deltas, [deltas[(j - k) % n] for j in range(n)])]
            checks["per_phase_split_delta_s"] = isinstance(claimed, list) and any(
                len(claimed) == n and all(close(c, [x, -x], 0, 0.5) for c, x in zip(claimed, d)) for d in orders)
        else:
            checks["per_phase_split_delta_s"] = isinstance(claimed, list) and all(is_num(c) for c in claimed)
        wrong = [k for k, ok in checks.items() if not ok]
        if wrong:
            bad.append({"tls": tid, "fields": wrong, "loaded": p})
    return GateResult(name, not bad, "tls rows match the loaded programs" if not bad else f"{len(bad)} rows differ",
                      {"sample": bad})


def topology(network):
    roads = [edge for edge in network.iter("edge") if not edge.get("id", "").startswith(":")]
    return {
        "junctions": {node.get("id") for node in network.iter("junction") if not node.get("id", "").startswith(":")},
        "roads": {(edge.get("id"), edge.get("from"), edge.get("to")) for edge in roads},
        "lanes": {(edge.get("id"), lane.get("id"), lane.get("index")) for edge in roads for lane in edge.iter("lane")},
        "turns": {tuple(turn.get(attr) for attr in ("from", "fromLane", "to", "toLane"))
                  for turn in network.iter("connection") if not turn.get("from", "").startswith(":")},
    }


def has_vehicle_classes(types):
    classes = {node.get("vClass", "passenger") for node in types.iter("vType")} if types is not None else set()
    return "passenger" in classes and bool(classes & {"truck", "trailer"})


def gate_15_deliverables_loaded(output: Path, opts: dict | None, why: str, reference_topology: dict) -> GateResult:
    name = "15_deliverables_loaded"
    if opts is None:
        return GateResult(name, False, why)
    problems = []
    trees = delivery_trees(output)
    net = Path(os.path.normpath(opts["net-file"])) if opts.get("net-file") else None
    want_net = output / "network.net.xml"
    net_fd = open_in_tree(net, trees) if net is not None else None
    if net is None:
        problems.append("the configuration loads no network")
    elif net_fd is None:
        problems.append(f"the loaded network {net} is missing or not a regular file inside input/ or "
                        "output/ reached without a link")
    elif net != want_net:
        want_fd = open_in_tree(want_net, trees)
        same = want_fd is not None and same_bytes(net_fd, want_fd)
        if want_fd is not None:
            os.close(want_fd)
        if not same:
            problems.append(f"the loaded network {net} is not network.net.xml or a byte-identical copy")
    adds = split_files(opts.get("additional-files", ""))
    either = set(adds) | set(split_files(opts.get("route-files", "")))
    # SUMO reads vehicles, routes and types from route and additional files alike; signal
    # programs and bus stops only from additional files
    for f in ("demand/routes.rou.xml", "additionals/vtypes.add.xml"):
        if output / f not in either:
            problems.append(f"{f} is not loaded (as a route or an additional file)")
    for f in ("additionals/tlsLogic.add.xml", "additionals/bus_stops.add.xml"):
        if output / f not in adds:
            problems.append(f"{f} is not loaded as an additional file")
    vt = parse_xml(output / "additionals/vtypes.add.xml")
    if not has_vehicle_classes(vt):
        problems.append("additionals/vtypes.add.xml must define both passenger and heavy goods vehicle types")
    stops = parse_xml(output / "additionals/bus_stops.add.xml")
    net_root = parse_fd(net_fd) if net_fd is not None else None
    if net_root is not None:
        for part, members in topology(net_root).items():
            if members != reference_topology[part]:
                problems.append(f"loaded network {part} differ from starter topology")
    lanes = set() if net_root is None else {ln.attrib.get("id") for ln in net_root.iter("lane")}
    if stops is None or not any(s.attrib.get("lane") in lanes for s in stops.iter("busStop")):
        problems.append("additionals/bus_stops.add.xml has no busStop on a lane of the loaded network")
    return GateResult(name, not problems, "ok" if not problems else "; ".join(problems),
                      {"problems": problems})


# --------------------------------------------------------------------------
# main entry
# --------------------------------------------------------------------------


def read_report(output: Path):
    try:
        return json.loads((output / "calibration_report.json").read_text(encoding="utf-8-sig")), ""
    except FileNotFoundError:
        return None, "calibration_report.json missing"
    except (ValueError, UnicodeDecodeError, OSError) as e:
        return None, f"calibration_report.json is not JSON: {e}"


def evaluate(output: Path, assets: Path) -> dict:
    gt = load_ground_truth(assets)
    gates: list[GateResult] = [gate_1_tree(output)]
    doc, parse_error = read_report(output)
    schema = gate_12_schema(doc, parse_error)
    report = doc if isinstance(doc, dict) else {}
    agent_seeds = sorted({s for s in (report.get("agent_seeds") or []) if is_int(s)}) \
        if isinstance(report.get("agent_seeds"), list) else []
    rerun_seeds = sorted(set(agent_seeds) | set(HIDDEN_SEEDS))

    scratch = Path(tempfile.mkdtemp(prefix="sumo_verify_"))
    try:
        prepare_permissions(output, scratch)
        runner = Runner(scratch)
        cfg = output / "simulation/sumocfg.sumocfg"
        if cfg.is_file():
            opts, saved, why = effective_config(runner, cfg)
        else:
            opts, saved, why = None, None, "simulation/sumocfg.sumocfg missing"
        if opts is not None:
            programs, tls_why = load_tls_programs(split_files(opts.get("additional-files", "")),
                                                  delivery_trees(output))
        else:
            programs, tls_why = None, why
        gates += gates_2_3_4_tls(programs, tls_why, gt["signals_reference"])
        deliverables = gate_15_deliverables_loaded(output, opts, why, gt["topology"])
        corridor_edges = {cid: info["edges"] for cid, info in gt["corridor_tt"].items()}
        rr = rerun(runner, saved, rerun_seeds, gt, corridor_edges) if opts is not None else None
        if schema.passed and deliverables.passed and gate_9_rerun_success(rr, why, rerun_seeds).passed:
            types_path = output / "additionals/vtypes.add.xml"

            def replay(parameter, value, seeds):
                return sweep_flows(runner, saved, types_path, parameter, value, seeds, gt["public_counts"])

            checks, error = sensitivity(report, rr, gt, numeric_parameters(ET.parse(types_path)), replay)
            schema.metric["sensitivity"] = checks
            if error:
                schema.passed = False
                schema.detail = error
                schema.metric["errors"].append(error)
        else:
            schema.metric["sensitivity"] = "not checked: requires valid schema, wiring and rerun"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    gates.append(gate_9_rerun_success(rr, why, rerun_seeds))
    ok_rr = rr if rr is not None and not rr.get("error") and rr["seeds_completed"] else \
        {"seeds_completed": [], "per_seed": {}}
    g5 = gate_5_trip_total(ok_rr, gt["control_totals"]["am_peak_trip_total"])
    g6 = gate_6_flow_rmse_holdout(ok_rr, gt)
    gates += [g5, g6, gate_7_corridor_tt_rmse(ok_rr, gt), gate_8_geh_lt5_holdout(ok_rr, gt)]
    g10, det_actual = gate_10_report_detectors(report, ok_rr, gt)
    gates += [g10, gate_11_report_corridors(report, ok_rr, gt), schema,
              gate_13_report_summary(report, ok_rr, gt, det_actual), gate_14_report_tls(report, programs, gt),
              deliverables]
    order = {g.name: int(g.name.split("_")[0]) for g in gates}
    gates.sort(key=lambda g: order[g.name])
    passed = sum(g.passed for g in gates)
    result = {"reward": 1.0 if passed == len(gates) else 0.0, "passed_gates": passed,
              "total_gates": len(gates), "failed_gates": [g.name for g in gates if not g.passed],
              "rerun_seeds": rerun_seeds, "gates": [g.to_dict() for g in gates]}
    if "ratio" in g6.metric:
        result["holdout_rmse_ratio"] = g6.metric["ratio"]
    if "rel_error" in g5.metric:
        result["trip_total_rel_error"] = g5.metric["rel_error"]
    return finite(result)
