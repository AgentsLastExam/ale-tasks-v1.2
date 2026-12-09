"""Score the four deliverables, then rerun analysis.R isolated on an altered snapshot.

This separate verifier runs on the Task's own image, so input/ (the GDC snapshot), R and its
packages are the ones the agent had. ALE restores the declared artifacts (output/cohort.csv,
cox_results.json, km_plot.png and analysis.R; regular files only, never links) at their paths.

1. This process (root) reads the four files without following links (at most MAX_FILE_BYTES
   each) and checks the gates of score_outputs.py against the reference in assets/. A failed
   gate scores 0 and nothing is run.
2. analysis.R is parsed (R's parse(), which runs none of it). The snapshot is then altered as
   assets/altered/alteration.json says (review R3): one reference patient's only primary-tumour
   STAR-Counts file is removed with its /files entry, and one alive patient is recorded as dead
   30 days after their last contact. analysis.R is run as ``Rscript <output>/analysis.R`` as the
   account ``reproducer`` (isolation.py): no network (a seccomp filter refuses every socket but
   AF_UNIX), no way to gain privileges, a new empty working directory, home and TMPDIR, the thread
   variables at 4 (the Task's CPUs) and at most RERUN_LIMIT_S seconds of wall clock, stated in
   the instruction. Before the run, output/ holds only analysis.R (the submitted cohort.csv,
   cox_results.json and km_plot.png are removed) and belongs to the account. When the run ends or
   times out, every thread group of the account is killed (zombie leaders included), and no
   thread of the account may be left before anything is read. Before each run the container's
   desktop and every process that is not root's are stopped (isolation.quiet_container); a
   process of another account found after a run scores 0 with the reason.
3. The regenerated output/cohort.csv, cox_results.json and km_plot.png are read like the
   submission and checked by the same gates against the altered snapshot's reference
   (assets/altered/: its cohort, derived by the reference solution, and make_expected.R's
   statistics), so a script that writes fixed copies of the submission does not pass.

Reward: 0 when a gate fails; else 0.875 + 0.05 (analysis.R parses) + 0.0375 (the regenerated
cohort.csv is the altered snapshot's cohort) + 0.0375 (the regenerated cox_results.json holds its
statistics and a valid km_plot.png is regenerated). Nothing analysis.R prints counts. A failure of
the isolation or of the reference data is a verifier error, never a score.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import sysconfig
import tempfile
from pathlib import Path

from orbit_verify import write

import isolation
import score_outputs as so

BASE = Path("/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base")
OUTPUT = BASE / "output"
GDC = BASE / "input" / "gdc_dr46"
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
ALTERED = ASSETS / "altered"
FILES = ("cohort.csv", "cox_results.json", "km_plot.png", "analysis.R")
MAX_FILE_BYTES = 64 * 1024 * 1024
RERUN_LIMIT_S = 1800.0
PARSE_LIMIT_S = 120.0
SCRIPT = OUTPUT / "analysis.R"


def _root_only(path: Path, what: str) -> None:
    """The verifier's own programs and results must be writable by root alone."""
    info = os.stat(path)
    if info.st_uid != 0 or info.st_mode & 0o002 or (info.st_mode & 0o020 and info.st_gid != 0):
        raise RuntimeError(f"{what} {path} is not root-owned and root-writable only "
                           f"(uid {info.st_uid}, mode {stat.S_IMODE(info.st_mode):o})")


def _check_verifier_paths() -> None:
    HERE.chmod(0o700)
    _root_only(HERE, "the stage directory")
    _root_only(Path(os.path.realpath(sys.executable)), "the interpreter")
    for key in ("stdlib", "purelib", "platlib"):
        _root_only(Path(sysconfig.get_paths()[key]), f"the interpreter's {key}")
    _root_only(Path("/logs/verifier"), "the result directory")
    _root_only(Path(os.path.realpath("/usr/bin/Rscript")), "Rscript")
    _root_only(Path("/usr/lib/R/library"), "R's library")


def _read(name: str) -> tuple[bytes | None, str | None]:
    """A deliverable's bytes, or None and why (missing, not a regular file, too large or, as in
    v1.1, empty)."""
    data, why = isolation.read_regular(BASE, ("output", name), MAX_FILE_BYTES)
    if data is not None and not data:
        return None, f"{OUTPUT / name} is empty"
    return data, why


def _private_dir(prefix: str, account) -> Path:
    path = Path(tempfile.mkdtemp(prefix=prefix, dir="/tmp"))
    os.chown(path, account.pw_uid, account.pw_gid)
    path.chmod(0o700)
    return path


def _reference(directory: Path, patients: int) -> tuple[dict, so.Targets]:
    rows = so.load_reference((directory / "reference_cohort.csv").read_bytes(), patients)
    targets = so.load_targets(json.loads((directory / "expected_stats.json").read_text()))
    if targets.counts["n_patients"] != patients:
        raise RuntimeError(f"{directory}/expected_stats.json is not for {patients} patients")
    return rows, targets


def _check(files: dict[str, bytes | None], problems: dict[str, str], reference: dict, targets: so.Targets
           ) -> tuple[list[str], list[str], list[str], so.ResultsCheck | None]:
    """Failures of the cohort, of cox_results.json and of km_plot.png against one reference."""
    cohort = [f"{name}: {why}" for name, why in problems.items() if name == "cohort.csv"]
    results = [f"{name}: {why}" for name, why in problems.items() if name == "cox_results.json"]
    plot = [f"{name}: {why}" for name, why in problems.items() if name == "km_plot.png"]
    check = None
    if files.get("cohort.csv") is not None:
        try:
            cohort.extend(so.compare_cohort(so.parse_cohort(files["cohort.csv"]), reference))
        except so.InvalidOutput as exc:
            cohort.append(str(exc))
    if files.get("cox_results.json") is not None:
        try:
            check = so.check_results(so.parse_results(files["cox_results.json"]), targets)
            results.extend(check.problems)
        except so.InvalidOutput as exc:
            results.append(str(exc))
    if files.get("km_plot.png") is not None:
        try:
            so.validate_png(files["km_plot.png"])
        except so.InvalidOutput as exc:
            plot.append(str(exc))
    return cohort, results, plot, check


def _alter_snapshot() -> dict:
    """Apply assets/altered/alteration.json to input/gdc_dr46 (this Sandbox's copy of the image)."""
    alteration = json.loads((ALTERED / "alteration.json").read_text())
    user = os.stat(GDC)
    for name in ("files_star_counts.json", "cases_clinical.json"):
        target = GDC / name
        shutil.copyfile(ALTERED / name, target)
        os.chown(target, user.st_uid, user.st_gid)
        target.chmod(0o644)
    removed = GDC / "star_counts" / alteration["removed_file_id"]
    if not removed.is_dir():
        raise RuntimeError(f"{removed} is not in the snapshot")
    shutil.rmtree(removed)
    return alteration


def _prepare_rerun(account) -> None:
    """output/ holds only analysis.R, and it and output/ belong to the account."""
    for entry in os.listdir(OUTPUT):
        path = OUTPUT / entry
        if entry == "analysis.R":
            continue
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            path.unlink()
    for path in (OUTPUT, SCRIPT):
        os.lchown(path, account.pw_uid, account.pw_gid)
    OUTPUT.chmod(0o755)
    SCRIPT.chmod(0o644)


def _run(command: str, account, limit: float) -> isolation.RunResult:
    home = _private_dir("reproducer-home-", account)
    tmp = _private_dir("reproducer-tmp-", account)
    cwd = _private_dir("reproducer-cwd-", account)
    try:
        result = isolation.run(cwd, command, home, limit, HERE, tmpdir=tmp)
        left = isolation.account_threads(account.pw_uid)
        if left:  # kill_account returned, so nothing may run on while the outputs are read
            raise RuntimeError(f"threads of {account.pw_name} still alive after the run: {left}")
        return result
    finally:
        for path in (home, tmp, cwd):
            shutil.rmtree(path, ignore_errors=True)


def _summary(run: isolation.RunResult, prefix: str) -> dict:
    return {f"{prefix}_exit_code": run.exit_code, f"{prefix}_seconds": run.seconds,
            f"{prefix}_timed_out": int(run.timed_out), f"{prefix}_processes_killed": run.killed,
            f"{prefix}_threads_left": len(isolation.account_threads(isolation.account().pw_uid)),
            f"{prefix}_log_head": run.log_head, f"{prefix}_log_tail": run.log_tail}


def main() -> None:
    _check_verifier_paths()
    reference, targets = _reference(ASSETS, 486)
    altered_reference, altered_targets = _reference(ALTERED, 485)
    files, problems = {}, {}
    for name in FILES:
        files[name], why = _read(name)
        if why:
            problems[name] = why
    cohort, results, plot, check = _check(files, problems, reference, targets)
    failed = cohort + results + plot + ([f"analysis.R: {problems['analysis.R']}"] if "analysis.R" in problems else [])
    if failed:
        write({"reward": 0.0, "gates_passed": 0, "failed_gates": so.shown(failed[:30])})
        return

    account = isolation.account()
    _prepare_rerun(account)
    parse = _run(f"Rscript -e 'invisible(parse(file = \"{SCRIPT}\"))'", account, PARSE_LIMIT_S)
    syntax_ok = parse.exit_code == 0 and not parse.timed_out
    report: dict = {"gates_passed": 1, "cox_ties": check.ties.get("cox"), "ph_ties": check.ties.get("ph"),
                    "analysis_parses": int(syntax_ok), "parse_log_tail": parse.log_tail[-2000:]}
    cohort_follows = results_follow = plot_valid = False
    notes: list[str] = []
    if syntax_ok:
        report["alteration"] = _alter_snapshot()
        run = _run(f"Rscript '{SCRIPT}'", account, RERUN_LIMIT_S)
        report.update(_summary(run, "rerun"))
        if run.timed_out:
            notes.append(f"analysis.R was still running after {RERUN_LIMIT_S:.0f} s")
        else:
            regenerated, why_not = {}, {}
            for name in ("cohort.csv", "cox_results.json", "km_plot.png"):
                regenerated[name], why = _read(name)
                if why:
                    why_not[name] = why
            cohort, results, plot, _ = _check(regenerated, why_not, altered_reference, altered_targets)
            cohort_follows, results_follow, plot_valid = not cohort, not results, not plot
            notes.extend(f"regenerated {problem}" for problem in cohort + results + plot)
    else:
        notes.append("analysis.R is not valid R (parse() failed), so it was not run")
    write({
        "reward": so.reward(syntax_ok=syntax_ok, cohort_regenerated=cohort_follows,
                            results_regenerated=results_follow and plot_valid),
        "rerun_cohort_follows": int(cohort_follows),
        "rerun_results_follow": int(results_follow),
        "rerun_plot_valid": int(plot_valid),
        "rerun_notes": so.shown(notes[:20]),
        **so.shown(report),
        **isolation.evidence(),
    })


if __name__ == "__main__":
    try:
        main()
    except isolation.OtherAccounts as escaped:  # only the run can have started them
        write({"reward": 0.0, "reason": str(escaped), "other_accounts_after_run": escaped.processes,
               **isolation.evidence()})
