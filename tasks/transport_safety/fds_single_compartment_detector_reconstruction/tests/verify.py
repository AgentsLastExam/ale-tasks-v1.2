"""Run the submitted reconstruction CLI on four scenarios, isolated, and score what it writes.

This separate verifier runs on the Task's own image, so the Python 3.12 and FDS 6.10.1 are the
ones the agent had. ALE restores the agent's output/ (regular files and directories, never
links) at its path. For each scenario, visible (weight 0.55) and hidden_alpha, hidden_beta,
hidden_gamma (0.15 each; v1.1: 0.45 shared by the hidden scenarios), this script:

1. copies the scenario's input files from assets/scenarios/<name> into a new directory
   ``/tmp/fdsv-*/<random>/scenario`` (root-owned, read-only for the CLI; the name says nothing
   about the scenario) and makes an empty output directory and an empty home for the account,
   at random names in that root-owned directory;
2. runs ``/opt/python/bin/python3 reconstruct_fire_case.py --input-dir <scenario> --output-dir
   <output>`` from output/ as the account ``reconstructor`` (isolation.py: no network, no new
   privileges, it owns output/ and its run directories only, it cannot read this stage
   directory), at most CLI_LIMIT_S = 30 s, stated in the instruction; all of its processes are
   killed when it exits. A timeout or a non-zero exit scores the scenario 0 (v1.1);
3. reads the seven outputs as root, only regular files of at most MAX_FILE_BYTES that are not
   links (lstat + O_NOFOLLOW). Unsafe or oversized outputs and an absent or empty deck score
   the scenario 0. Missing or empty companion files lose their component and any dependent
   memo citations, not independent work;
4. checks the deck's gate (fds_deck.py) against this stage directory's own copy of the inputs:
   the required records and IDs and the geometry the inputs give (CHID, T_END, mesh, openings
   as OPEN boundary planes, obstructions, detector XYZ); when it holds, runs FDS 6.10.1 set-up
   on the deck (T_END replaced by 0) as the same account, at most FDS_LIMIT_S, and any ERROR in
   FDS's output, or no "STOP: Set-up only", fails the gate too. A failed gate scores the
   scenario 0 (v1.1's gate). FDS runs in a directory and with a home made only after the CLI's
   processes are dead, at names it never saw; root writes the deck there with O_CREAT|O_EXCL|
   O_NOFOLLOW and changes owners through descriptors only, so nothing the CLI left can turn a
   root write into a write elsewhere;
5. scores the deck's computed values (the nine ramp points, HRRPUA, the fire vent's square,
   each detector's PROP) as the share of those checks that pass, as v1.1 scored passed/total,
   and the other six outputs against assets/reference/<name> (scoring.py), with v1.1's weights
   out of 100: deck 18, HRR 14, detectors 22, tenability 18, grid 14, manifest 6, memo 8.

The reward is the weighted mean of the scenario scores divided by 100, clamped to [0, 1].
Nothing the CLI or FDS prints counts. Before every account run the container's desktop and every
process that is not root's are stopped (isolation.quiet_container); a process of another account
found after a run scores 0 with the reason. Root never writes into a path an account process could
have prepared, and the launchers run isolation.py's source as read at start (``-c``), never an
import from a directory; the stage directory's contents are hashed at start and must be
unchanged at the end. A failure of the isolation, of this script or of the hidden data is a
verifier error, never a 0.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import stat
import sys
import sysconfig
import tempfile
from pathlib import Path

from orbit_verify import write

import fds_deck
import isolation
import scoring

BASE = Path("/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base")
OUTPUT = BASE / "output"
CLI = "reconstruct_fire_case.py"
PYTHON = "/opt/python/bin/python3"
FDS = "/opt/fds-smv-6.10.1/bin/fds"
FDS_ENV = {"OMP_NUM_THREADS": "1"}  # Intel MPI's variables come with every run (isolation.FDS_VARIABLES)
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
SCENARIOS = (("visible", 0.55), ("hidden_alpha", 0.15), ("hidden_beta", 0.15), ("hidden_gamma", 0.15))
INPUT_FILES = ("incident_brief.json", "room_geometry.json", "detector_datasheets.csv", "field_sensor_traces.csv",
               "partial_fds/compartment_template.fds", "docs/FDS_RECONSTRUCTION_CONTRACT.md", "docs/file_manifest.md")
CONTRACT = "docs/FDS_RECONSTRUCTION_CONTRACT.md"
OUTPUTS = ("completed_case.fds", "device_manifest.json", "hrr_reconstruction.csv", "detector_activation.csv",
           "tenability_summary.csv", "grid_sensitivity.csv", "engineering_memo.md")
CLI_LIMIT_S = 30.0
FDS_LIMIT_S = 120.0
MAX_FILE_BYTES = 4 * 1024 * 1024
WEIGHTS = {"deck": 18, "hrr": 14, "detectors": 22, "tenability": 18, "grid": 14, "manifest": 6, "memo": 8}


def _root_only(path: Path, what: str) -> None:
    """The verifier's own programs and results must be writable by root alone."""
    info = os.stat(path)
    if info.st_uid != 0 or info.st_mode & 0o002 or (info.st_mode & 0o020 and info.st_gid != 0):
        raise RuntimeError(f"{what} {path} is not root-owned and root-writable only "
                           f"(uid {info.st_uid}, mode {stat.S_IMODE(info.st_mode):o})")


def _check_verifier_paths() -> None:
    HERE.chmod(0o700)
    _root_only(HERE, "the stage directory")
    for program, what in ((sys.executable, "the verifier's interpreter"), (PYTHON, "the CLI's interpreter"),
                          (FDS, "FDS")):
        _root_only(Path(os.path.realpath(program)), what)
    for key in ("stdlib", "purelib", "platlib"):
        _root_only(Path(sysconfig.get_paths()[key]), f"the interpreter's {key}")
    _root_only(Path("/logs/verifier"), "the result directory")


def _stage_digest() -> str:
    """What this stage directory holds (paths, types, contents): unchanged at the end, or the
    verifier fails."""
    digest = hashlib.sha256()
    for path in sorted(HERE.rglob("*")):
        if "__pycache__" in path.parts:
            continue
        info = os.lstat(path)
        digest.update(f"{path.relative_to(HERE)}\0{stat.S_IFMT(info.st_mode)}\0".encode())
        if stat.S_ISREG(info.st_mode):
            digest.update(path.read_bytes())
        elif stat.S_ISLNK(info.st_mode):
            digest.update(os.readlink(path).encode())
    return digest.hexdigest()


def _is(path: Path, kind) -> bool:
    try:
        return kind(os.lstat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _hand_output_to(account) -> None:
    """The account owns output/ (ALE restored it as root); links are never there."""
    os.lchown(OUTPUT, account.pw_uid, account.pw_gid)
    for directory, names, files in os.walk(OUTPUT):
        for name in names + files:
            os.lchown(os.path.join(directory, name), account.pw_uid, account.pw_gid)


class Scenario:
    """A hidden or visible scenario as this stage directory holds it (never the CLI's copy)."""

    def __init__(self, name: str, weight: float):
        self.name, self.weight = name, weight
        folder = ASSETS / "scenarios" / name
        self.folder = folder
        self.brief = json.loads((folder / "incident_brief.json").read_text(encoding="utf-8"))
        self.geometry = json.loads((folder / "room_geometry.json").read_text(encoding="utf-8"))
        with (folder / "detector_datasheets.csv").open(newline="", encoding="utf-8") as handle:
            self.detectors = list(csv.DictReader(handle))
        self.reference = {name: (ASSETS / "reference" / self.name / name).read_bytes() for name in OUTPUTS}
        hrr = list(csv.DictReader(io.StringIO(self.reference["hrr_reconstruction.csv"].decode("utf-8"))))
        self.peak = max(float(row["hrr_kw"]) for row in hrr)
        self.ramp = [(float(row["time_s"]), float(row["hrr_kw"]) / self.peak) for row in hrr]


def _hand_over(path: Path, account, mode: int) -> Path:
    """Give a directory root has just made to the account, through its descriptor."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchown(fd, account.pw_uid, account.pw_gid)
        os.fchmod(fd, mode)
    finally:
        os.close(fd)
    return path


def _account_dir(parent: Path, account, mode: int) -> Path:
    """A new directory at a random name in ``parent`` (root's, which no account process can
    write), handed to the account."""
    return _hand_over(Path(tempfile.mkdtemp(dir=parent)), account, mode)


def _stage(root: Path, scenario: Scenario, account) -> tuple[Path, Path, Path]:
    """The CLI's run: a root-owned copy of the scenario's inputs, an empty output directory and
    an empty home, all new, under a new root-owned directory."""
    run_dir = Path(tempfile.mkdtemp(dir=root))
    run_dir.chmod(0o711)
    inputs = run_dir / "scenario"
    for rel in INPUT_FILES:
        target = inputs / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        source = BASE / "input/project/input/visible" if rel == CONTRACT else scenario.folder
        shutil.copyfile(source / rel, target)
        target.chmod(0o644)
    for directory in [inputs, *(p for p in inputs.rglob("*") if p.is_dir())]:
        directory.chmod(0o755)
    return inputs, _account_dir(run_dir, account, 0o755), _account_dir(run_dir, account, 0o700)


def _write_deck(folder: Path, text: str, account) -> None:
    """Root writes the set-up deck into a directory it has just made, never through a link."""
    fd = os.open(folder / "case.fds", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        os.fchown(fd, account.pw_uid, account.pw_gid)
        with os.fdopen(os.dup(fd), "w", encoding="utf-8") as handle:
            handle.write(text)
    finally:
        os.close(fd)


def score_scenario(root: Path, scenario: Scenario, account) -> dict:
    inputs, out, home = _stage(root, scenario, account)
    run = isolation.run(OUTPUT, [PYTHON, str(OUTPUT / CLI), "--input-dir", str(inputs), "--output-dir", str(out)],
                        home, CLI_LIMIT_S)
    report = {"score": 0.0, "cli_exit_code": run.exit_code, "cli_seconds": run.seconds,
              "cli_timed_out": run.timed_out, "cli_processes_killed": run.killed,
              "cli_log_tail": run.log_tail[-1500:]}
    if run.timed_out:
        return {**report, "reason": f"the CLI was still running after {CLI_LIMIT_S:.0f} s"}
    if run.exit_code != 0:
        return {**report, "reason": f"the CLI exited with status {run.exit_code}"}
    files, problems = {}, {}
    for name in OUTPUTS:
        data, why = isolation.read_regular(out, (name,), MAX_FILE_BYTES)
        if why is None and not data:
            why = f"{name} is empty"
        if why:
            problems[name] = why
        files[name] = data
    if problems:
        report["file_problems"] = problems
    if any(data is None for data in files.values()):
        return {**report, "reason": "non-regular or oversized output"}
    if not files["completed_case.fds"]:
        return {**report, "reason": "missing or empty deck"}

    try:
        deck_text = files["completed_case.fds"].decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return {**report, "reason": "the deck fails the gate", "deck_problems": [f"the deck is not UTF-8: {exc}"]}
    records, deck_problems, deck_checks = fds_deck.check(deck_text, scenario.brief, scenario.geometry,
                                                         scenario.detectors, scenario.ramp, scenario.peak)
    if deck_problems:
        return {**report, "reason": "the deck fails the gate", "deck_problems": deck_problems[:12]}
    # The CLI's processes are all dead (isolation.run killed them); FDS gets a new directory and
    # a new home at names the CLI never saw.
    fds_dir = Path(tempfile.mkdtemp(dir=root))
    _write_deck(fds_dir, fds_deck.setup_input(deck_text, records), account)
    _hand_over(fds_dir, account, 0o755)
    fds_home = _account_dir(root, account, 0o700)
    setup = isolation.run(fds_dir, [FDS, "case.fds"], fds_home, FDS_LIMIT_S, extra_env=FDS_ENV,
                          log_limit=256 * 1024)
    report.update({"fds_exit_code": setup.exit_code, "fds_seconds": setup.seconds, "fds_timed_out": setup.timed_out})
    setup_problems = fds_deck.setup_problems(setup.log)
    if setup.timed_out:
        setup_problems.append(f"FDS set-up was still running after {FDS_LIMIT_S:.0f} s")
    if setup_problems:
        return {**report, "reason": "FDS 6.10.1 set-up rejects the deck", "deck_problems": setup_problems,
                "fds_log_tail": setup.log_tail[-1500:]}

    ref = scenario.reference
    parts = {
        "deck": (sum(ok for _what, ok in deck_checks) / len(deck_checks),
                 [f"completed_case.fds: {what} fails" for what, ok in deck_checks if not ok]),
        "hrr": scoring.score_hrr(files["hrr_reconstruction.csv"], ref["hrr_reconstruction.csv"]),
        "detectors": scoring.score_detectors(files["detector_activation.csv"], ref["detector_activation.csv"]),
        "tenability": scoring.score_tenability(files["tenability_summary.csv"], ref["tenability_summary.csv"]),
        "grid": scoring.score_grid(files["grid_sensitivity.csv"], ref["grid_sensitivity.csv"]),
        "manifest": scoring.score_manifest(files["device_manifest.json"], ref["device_manifest.json"]),
        "memo": scoring.score_memo(files["engineering_memo.md"], files, ref),
    }
    score = sum(WEIGHTS[k] * fraction for k, (fraction, _m) in parts.items())
    return {**report, "score": round(score, 4), "reason": "scored",
            "components": {k: round(fraction, 4) for k, (fraction, _m) in parts.items()},
            "messages": [m for _f, messages in parts.values() for m in messages][:24]}


def main() -> None:
    _check_verifier_paths()
    before = _stage_digest()
    scenarios = [Scenario(name, weight) for name, weight in SCENARIOS]
    account = isolation.account()
    if not (_is(OUTPUT, stat.S_ISDIR) and _is(OUTPUT / CLI, stat.S_ISREG)):
        write({"reward": 0.0, "reason": f"{OUTPUT / CLI} is missing or not a regular file"})
        return
    _hand_output_to(account)
    root = Path(tempfile.mkdtemp(prefix="fdsv-", dir="/tmp"))
    root.chmod(0o711)
    results = {}
    try:
        for scenario in scenarios:
            results[scenario.name] = score_scenario(root, scenario, account)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    if _stage_digest() != before:
        raise RuntimeError(f"the stage directory {HERE} changed while the verifier ran")
    total = sum(s.weight * results[s.name]["score"] for s in scenarios) / 100.0
    write({
        "reward": min(1.0, max(0.0, round(total, 6))),
        "weighted_points": round(100 * total, 6),
        **{f"score_{name}": result["score"] for name, result in results.items()},
        "cli_timeouts": sum(1 for r in results.values() if r["cli_timed_out"]),
        "cli_processes_killed": sum(r["cli_processes_killed"] for r in results.values()),
        "stage_unchanged": 1,
        "scenarios": results,
        **isolation.evidence(),
    })


if __name__ == "__main__":
    try:
        main()
    except isolation.OtherAccounts as escaped:  # only the run can have started them
        write({"reward": 0.0, "reason": str(escaped), "other_accounts_after_run": escaped.processes,
               **isolation.evidence()})
