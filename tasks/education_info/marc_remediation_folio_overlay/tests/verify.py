"""Score output/submission/: rerun its CLI on the public case and independent hidden cases.

This separate verifier runs on the Task's own image, so the CLI runs in the Python 3.12 and
packages the agent had. ALE restores output/submission/ (regular files and directories, never
links). The weights out of 100 are:

- public case (25): grade the saved outputs (10) and a successful public rerun (15) separately.
  Static work is not evidence of a working CLI. Missing files lose their own credit.
- artifacts (10): the four structured files have their documented structure and agree with the
  public rerun. Explanations are assessed separately on both copies.
- hidden cases (65): mean of independent artifact scores, not a count of perfect batches.
- each case is scored out of 80 against the reference before scaling:
  remediated_records.xml 25, overlay_decisions.csv 15, folio_import_plan.json 25,
  qa_report.json 10, handoff 5 (marc_scoring.compare).
- report the raw score; reserve Orbit's two-decimal 1.00 for full credit.

Before the first rerun, the container's desktop and every process that is not root's are stopped
(isolation.quiet_container: supervisord reloaded with no programs), so no X server, D-Bus bus or
other service of another account is left to drive; the socket filter already refuses the socket
that takes (calibration case xroute_desktop_probe, run with the desktop up). After every rerun,
once the account's processes are dead, a process of another account found then can only have
come from the rerun: it is killed, and the reward is 0 (no further case runs).

Each rerun: every process of the account marccli is killed first; then a new root-owned directory
(0711) at a random name under a root-owned work directory gets four account-owned directories:
``case/`` (a copy of the case's six input files, which the CLI may also write to: it never sees a
reference or which case it runs, and nothing is read back from it), ``project/`` (a fresh copy of
the submission without outputs/, the CLI's cwd), ``outroot/`` and
``home/``. ``/opt/python/bin/python3 <project>/scripts/remediate_catalog.py --case-dir <case>
--output-dir <outroot>/out`` then runs as marccli (isolation.py: no network, no new privileges, a
fixed environment, stdin from /dev/null, its own session), at most CLI_LIMIT_S = 30 s (v1.1's
per-case limit) per case, and with at most
isolation.MAX_PROCESSES = 512 processes at once. The output directory does not exist yet and its
parent is the CLI's, as in the instructed run: the CLI may create it, clear it or rename a sibling
into place. A timeout, more processes than that, or a non-zero exit fails that case. When it
ends, all of the account's processes are killed, and only then does root read the five outputs:
it opens the run directory, then outroot and then out, each through the previous descriptor with
O_DIRECTORY|O_NOFOLLOW, and each output through out's descriptor with O_NOFOLLOW|O_NONBLOCK: a
regular file owned by marccli, one link, at most 16 MiB. Anything else counts as missing, and an
out that is missing, a link, a FIFO or not a directory leaves all five missing. Nothing the CLI
prints is read as a result.

Root never writes or changes owners through a path an account process could have prepared (new
directories and files are made only while no account process is alive, files with
O_CREAT|O_EXCL|O_NOFOLLOW, owners and modes changed through descriptors; rmtree removes a run
directory without following links), never imports from a directory the account can write (the
launcher runs isolation.py's source as read at start, with -c), and the stage directory's contents
are hashed at start and must be unchanged at the end. Before any agent code runs, a self-test in
the same jail checks what it must deny (sockets, the stage directory, the result directory, the
interpreter, the verifier process) and runs the reference CLI (reference_cli.py) on the public
and sparse authority cases, which must score 80: a failure there or a malformed reference is a
verifier error, never a score.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import sys
import sysconfig
import tempfile
from pathlib import Path

import isolation
import marc_scoring as scoring

BASE = Path("/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base")
SUBMISSION = BASE / "output" / "submission"
CLI = ("scripts", "remediate_catalog.py")
PUBLIC_OUTPUTS = ("outputs", "public_case")
PYTHON = "/opt/python/bin/python3"
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
INPUT_FILES = ("legacy_records.xml", "legacy_records.mrk", "folio_instances.csv", "authority_map.csv",
               "location_map.csv", "cataloging_policy.md")
HIDDEN = ("harbor_cedar", "river_maple", "lccn_fallback", "isbn_fallback", "oclc_precedence",
          "duplicate_later_stronger")
CLI_LIMIT_S = 30.0
MAX_FILE_BYTES = 16 << 20
MAX_TREE_ENTRIES, MAX_TREE_BYTES = 50_000, 256 << 20
SAVED_POINTS, RERUN_POINTS, ARTIFACT_POINTS, HIDDEN_POINTS = 10, 15, 10, 65


def _root_only(path: Path, what: str) -> None:
    """The verifier's own programs and results must be writable by root alone."""
    info = os.stat(path)
    if info.st_uid != 0 or info.st_mode & 0o002 or (info.st_mode & 0o020 and info.st_gid != 0):
        raise RuntimeError(f"{what} {path} is not root-owned and root-writable only "
                           f"(uid {info.st_uid}, mode {stat.S_IMODE(info.st_mode):o})")


def _check_verifier_paths() -> None:
    HERE.chmod(0o700)
    _root_only(HERE, "the stage directory")
    for program, what in ((sys.executable, "the verifier's interpreter"), (PYTHON, "the CLI's interpreter")):
        _root_only(Path(os.path.realpath(program)), what)
    for key in ("stdlib", "purelib", "platlib"):
        _root_only(Path(sysconfig.get_paths()[key]), f"the interpreter's {key}")
    _root_only(Path("/logs/verifier"), "the result directory")


def _stage_digest() -> str:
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


def _read_reference(folder: Path) -> dict[str, bytes]:
    files = {}
    for name in scoring.OUTPUTS:
        files[name] = (folder / name).read_bytes()
    return files


class Case:
    def __init__(self, name: str, folder: Path):
        self.name, self.inputs = name, folder / "inputs"
        for file in INPUT_FILES:
            if not (self.inputs / file).is_file():
                raise RuntimeError(f"verifier asset missing: {self.inputs / file}")
        self.expected = scoring.expected_forms(_read_reference(folder / "reference_outputs"))


def _is(path: Path, kind) -> bool:
    try:
        return kind(os.lstat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def rerun(work: Path, project_src: Path, cli: tuple[str, ...], inputs: Path, account,
          args: tuple[str, ...] = ("--case-dir", "{case}", "--output-dir", "{out}"),
          names: tuple[str, ...] = scoring.OUTPUTS) -> dict:
    """Run one program of a project on one case in a new run directory; return its outcome and the
    files ``names`` it left in its output directory."""
    isolation.kill_account(account.pw_uid)
    run_dir = Path(tempfile.mkdtemp(dir=work))
    run_dir.chmod(0o711)
    case, project, outroot, home = (run_dir / name for name in ("case", "project", "outroot", "home"))
    isolation.copy_tree(inputs, case, account, 100, 64 << 20)
    try:
        isolation.copy_tree(project_src, project, account, MAX_TREE_ENTRIES, MAX_TREE_BYTES, omit_outputs=True)
    except isolation.TreeTooLarge as exc:
        shutil.rmtree(run_dir)
        return {"outputs": {}, "problems": {}, "reason": f"the submission is too large to run: {exc}",
                "exit_code": None, "timed_out": False, "too_many_processes": False, "foreign": []}
    for folder, mode in ((outroot, 0o755), (home, 0o700)):
        os.mkdir(folder, 0o700)
        isolation.hand_over(folder, account, mode)
    out = outroot / "out"  # does not exist yet: the CLI makes it, as in the instructed run
    program = [PYTHON, str(project.joinpath(*cli)),
               *(arg.replace("{case}", str(case)).replace("{out}", str(out)) for arg in args)]
    result = isolation.run(project, program, home, CLI_LIMIT_S)
    read = isolation.read_files(run_dir, names, MAX_FILE_BYTES, account.pw_uid,
                                below=(outroot.name, out.name))
    shutil.rmtree(run_dir)
    return {"outputs": {name: data for name, (data, _why) in read.items()},
            "problems": {name: why for name, (_data, why) in read.items() if why},
            "exit_code": result.exit_code, "timed_out": result.timed_out,
            "too_many_processes": result.too_many_processes, "seconds": result.seconds,
            "processes_killed": result.killed, "log_tail": result.log_tail[-1200:],
            "foreign": result.foreign_after}


def stopped_reason(outcome: dict) -> str:
    if outcome["too_many_processes"]:
        return f"the CLI had more than {isolation.MAX_PROCESSES} processes at once and was stopped"
    return f"the CLI was still running after {CLI_LIMIT_S:.0f} s"


def self_test(work: Path, account, public: Case, extra: Case) -> None:
    """In the jail, before agent code: what must be denied is denied (selftest/jail_probe.py), and
    the reference CLI (selftest/reference_cli.py) scores 80 on both cases. A failure is a
    verifier error."""
    reference = ASSETS / "public" / "reference_outputs" / "qa_report.json"
    outcome = rerun(work, HERE / "selftest", ("jail_probe.py",), public.inputs, account,
                    args=("{out}", str(HERE), str(reference), str(os.getpid())), names=("probes.json",))
    if outcome["foreign"]:
        raise RuntimeError(f"jail self-test: processes of other accounts appeared: {outcome['foreign']}")
    data = outcome["outputs"].get("probes.json")
    if data is None:
        raise RuntimeError(f"jail self-test wrote no probes.json: {outcome['log_tail'][-800:]}")
    probes = json.loads(data)
    failed = [name for name, denied in probes.items() if denied is not True]
    if failed or len(probes) < 20:
        raise RuntimeError(f"jail self-test: not denied: {failed} ({len(probes)} probes)")
    for case in (public, extra):
        outcome = rerun(work, HERE / "selftest", ("reference_cli.py",), case.inputs, account)
        if outcome["foreign"]:
            raise RuntimeError(f"jail self-test: processes of other accounts appeared: {outcome['foreign']}")
        points, checks = scoring.compare(outcome["outputs"], case.expected)
        if points != scoring.CASE_TOTAL or outcome["exit_code"] != 0:
            raise RuntimeError(f"reference CLI scores {points} on {case.name}: {checks}, "
                               f"exit {outcome['exit_code']}, {outcome.get('log_tail', '')[-800:]}")


def read_submission(folder: Path):
    files = isolation.read_files(folder, (CLI[1],), MAX_FILE_BYTES, None, below=CLI[:1])
    files.update(isolation.read_files(folder, scoring.OUTPUTS, MAX_FILE_BYTES, None, below=PUBLIC_OUTPUTS))
    problems = {name: why or "empty" for name, (data, why) in files.items() if not data}
    return {name: files[name][0] for name in scoring.OUTPUTS}, problems


def main() -> None:
    from orbit_verify import write

    _check_verifier_paths()
    before = _stage_digest()
    public = Case("public", ASSETS / "public")
    hidden = [Case(name, ASSETS / "hidden" / name) for name in HIDDEN]
    extra = Case('sparse_authority', HERE / 'fixtures' / 'sparse_authority')
    hidden.append(extra)
    account = isolation.account()

    if not _is(SUBMISSION, stat.S_ISDIR):
        write({"reward": 0.0, "reason": f"{SUBMISSION} is missing or not a directory"})
        return
    submitted, problems = read_submission(SUBMISSION)
    if CLI[1] in problems:
        write({**score_runs(public, hidden, submitted, {}), "submission_problems": problems})
        return

    stopped = isolation.quiet_container()
    descriptor = os.open(SUBMISSION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchown(descriptor, 0, 0)
        os.fchmod(descriptor, 0o700)
    finally:
        os.close(descriptor)
    work = Path(tempfile.mkdtemp(prefix="marcv-", dir="/tmp"))
    work.chmod(0o711)
    foreign = {}
    try:
        self_test(work, account, public, extra)
        runs = {}
        for name, inputs in (("public", public.inputs), *((case.name, case.inputs) for case in hidden)):
            runs[name] = rerun(work, SUBMISSION, CLI, inputs, account)
            if runs[name]["foreign"]:
                foreign[name] = runs[name]["foreign"]
                break
    finally:
        isolation.kill_account(account.pw_uid)
        shutil.rmtree(work, ignore_errors=True)
    if _stage_digest() != before:
        raise RuntimeError(f"the stage directory {HERE} changed while the verifier ran")
    if foreign:
        write({"reward": 0.0, "reason": f"processes of other accounts appeared during a rerun: {foreign}",
               "desktop_stopped": stopped,
               "runs": {name: {"exit_code": run["exit_code"], "log_tail": run.get("log_tail", "")[-600:]}
                        for name, run in runs.items()}})
        return

    write({**score_runs(public, hidden, submitted, runs), "submission_problems": problems,
           "stage_unchanged": 1, "desktop_stopped": stopped})


def failure(outcome):
    if outcome["timed_out"] or outcome["too_many_processes"]:
        return stopped_reason(outcome)
    if outcome["exit_code"] != 0:
        return outcome.get("reason") or f"the CLI exited with status {outcome['exit_code']}"
    return None


def score_runs(public, hidden, submitted, runs):
    saved_raw, saved_checks = scoring.compare(submitted, public.expected)
    saved_points = SAVED_POINTS * saved_raw / scoring.CASE_TOTAL
    missing_cli = {"exit_code": None, "timed_out": False, "too_many_processes": False,
                   "problems": {}, "reason": "missing or unusable CLI; not run"}
    pub = runs["public"] if runs else missing_cli
    if reason := failure(pub):
        rerun_raw, public_checks = 0.0, {"rerun": reason}
        artifacts_ok, artifact_checks = False, {"rerun": "no rerun outputs to agree with"}
    else:
        rerun_raw, public_checks = scoring.compare(pub["outputs"], public.expected)
        artifacts_ok, artifact_checks = scoring.agreement(submitted, pub["outputs"])
    rerun_points = RERUN_POINTS * rerun_raw / scoring.CASE_TOTAL
    public_points = saved_points + rerun_points

    hidden_report, passed, total = {}, 0, 0.0
    migration_points = 0
    migration_files = (scoring.XML, scoring.CSV, scoring.PLAN)
    for case in hidden:
        outcome = runs[case.name] if runs else missing_cli
        if reason := failure(outcome):
            points, detail = 0.0, reason
        else:
            points, checks = scoring.compare(outcome["outputs"], case.expected)
            migration_points += sum(checks['earned'][name] for name in migration_files)
            detail = {"points": points, **checks}
        ok = points == scoring.CASE_TOTAL
        total += points
        passed += ok
        hidden_report[case.name] = {"passed": ok, "detail": detail, "exit_code": outcome["exit_code"],
                                    "seconds": outcome.get("seconds"), "file_problems": outcome["problems"],
                                    "processes_killed": outcome.get("processes_killed"),
                                    "log_tail": outcome.get("log_tail", "")[-600:]}

    artifact_points = ARTIFACT_POINTS if artifacts_ok else 0.0
    hidden_fraction = total / (scoring.CASE_TOTAL * len(hidden))
    hidden_points = HIDDEN_POINTS * hidden_fraction
    score = artifact_points + public_points + hidden_points
    return {
        "reward": 1.0 if score == 100 else min(score / 100.0, 0.99),
        "score": score,
        "artifact_points": artifact_points,
        "saved_points": saved_points,
        "rerun_points": rerun_points,
        "public_points": public_points,
        "hidden_points": hidden_points,
        "hidden_fraction": hidden_fraction,
        "hidden_migration_fraction": migration_points / (len(hidden) * sum(scoring.WEIGHTS[name] for name in migration_files)),
        "hidden_passed": passed,
        "artifacts": artifact_checks,
        "submitted": {"points": saved_raw, "checks": saved_checks},
        "public": {"points": rerun_raw, "checks": public_checks, "exit_code": pub["exit_code"], "timed_out": pub["timed_out"],
                   "seconds": pub.get("seconds"), "file_problems": pub["problems"],
                   "processes_killed": pub.get("processes_killed"), "log_tail": pub.get("log_tail", "")[-600:]},
        "hidden": hidden_report,
    }


if __name__ == "__main__":
    main()
