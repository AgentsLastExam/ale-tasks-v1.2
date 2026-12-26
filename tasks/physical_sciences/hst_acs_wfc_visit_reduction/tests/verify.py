"""Run the submitted output/reduce_visit.py on all three visits, isolated, and score its products.

This separate verifier runs on the Task's own image, so the Python and its eight packages are
the ones the agent had. ALE restores the agent's output/ (regular files and directories with
their modes, dot-files included, never links) at its path. As v1.1's evaluate() did, this
script copies the visible visit and the two hidden visits into
/tmp/agenthle_eval/hst_acs_wfc_visit_reduction/candidate_run/combined_input (from this stage
directory's assets/visits/, root-owned and read-only for the script) and runs once

    cd <task dir>/output && python reduce_visit.py --input <combined_input> --output <generated_output>

as the account `reducer` (isolation.py): it owns the task directory, output/ and the empty
generated_output/, has no network (a seccomp filter refuses every socket but AF_UNIX), cannot
gain privileges, gets a new empty $HOME, OMP/MKL/OPENBLAS_NUM_THREADS = 4 (the Task's CPUs) and
at most RUN_LIMIT_S = 1800 s of wall clock, stated in the instruction. Before it starts, the
container's desktop and every process that is not root are stopped (isolation.quiet_container),
so no X server, D-Bus bus or other service of another account is left for it to drive. When
bash exits, or at the limit, every process of the account is killed. A run that hits the limit
or exits non-zero scores 0 (v1.1: a non-zero exit scored 0), as the instruction states, and so
does a run after which a process of another account is found: only the run can have started it.

Then this process (root) reads each visit's five products under generated_output/<visit>/ (or,
as v1.1 accepted, generated_output/outputs/<visit>/), never following a link and only regular
files of at most MAX_FILE_BYTES each, and scores them with score_outputs.py against the
references in assets/reference/ (rebuilt from the generator's truth). A second isolated call
on a direct visit path qualifies part of the related science items. Nothing the script prints
counts. The reward is the mean over the three original visits of each visit's points divided by 106.

Both input and output roots are created before launch. The second output directory stays
root-only under a root-owned parent until the first call has finished and its files have
been scored. Both calls use the same isolation, cleanup and bounded regular-file reader.

A failure of the isolation, of this script or of the reference data is a verifier error, never
a 0.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import stat
import sys
import sysconfig
import tempfile
from pathlib import Path

from orbit_verify import write

import isolation
import control
import score_outputs as S

BASE = Path("/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base")
OUTPUT = BASE / "output"
RUN = Path("/tmp/agenthle_eval/hst_acs_wfc_visit_reduction/candidate_run")
INPUT = RUN / "combined_input"
GENERATED = RUN / "generated_output"
DIRECT = RUN / control.NAME
DIRECT_OUTPUT = RUN / "direct_output"
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
VISITS = ("acs_visit_f606w_lockman", "acs_visit_f475w_egs", "acs_visit_f814w_cosmos")
COMMAND = f"cd '{OUTPUT}' && python reduce_visit.py --input '{INPUT}' --output '{GENERATED}'"
RUN_LIMIT_S = 1800.0
DIRECT_LIMIT_S = 660.0
MAX_FILE_BYTES = 16 * 1024 * 1024


def _is(path: Path, kind) -> bool:
    try:
        return kind(os.lstat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _root_only(path: Path, what: str) -> None:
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


def finite(value):
    """JSON-safe copy: an unmatched star's error is inf, which reward.json cannot hold."""
    if isinstance(value, dict):
        return {k: finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def load_references() -> dict[str, S.Reference]:
    refs = {}
    for visit in VISITS:
        context = json.loads((ASSETS / "visits" / visit / "calibration_reference" / "acs_reference_context.json").read_text())
        files = {name: (ASSETS / "reference" / visit / name).read_bytes() for name in S.REQUIRED_VISIT_FILES}
        anchors = (ASSETS / "visits" / visit / "reference_catalogs" / "gaia_seed.csv").read_bytes()
        lines = (ASSETS / "reference" / visit / "image_lines.json").read_bytes()
        refs[visit] = S.Reference.load(visit, files, context, anchors, lines)
    return refs


def _prepare(account) -> Path | None:
    """Stage the run; returns the account's new $HOME, or None when there is no reduce_visit.py."""
    if not (_is(OUTPUT, stat.S_ISDIR) and _is(OUTPUT / "reduce_visit.py", stat.S_ISREG)):
        return None
    os.lchown(BASE, account.pw_uid, account.pw_gid)
    for directory, names, files in os.walk(OUTPUT):
        os.lchown(directory, account.pw_uid, account.pw_gid)
        for name in names + files:
            os.lchown(os.path.join(directory, name), account.pw_uid, account.pw_gid)
    if os.path.lexists(RUN.parent.parent):
        raise RuntimeError(f"{RUN.parent.parent} exists before the run")
    INPUT.mkdir(parents=True)
    for visit in VISITS:
        shutil.copytree(ASSETS / "visits" / visit, INPUT / visit, copy_function=shutil.copyfile)
    control.stage(DIRECT)
    for directory, names, files in os.walk(RUN.parent.parent):
        os.chmod(directory, 0o755)
        for name in files:
            os.chmod(os.path.join(directory, name), 0o644)
    GENERATED.mkdir()
    os.chown(GENERATED, account.pw_uid, account.pw_gid)
    DIRECT_OUTPUT.mkdir(mode=0o700)
    home = Path(tempfile.mkdtemp(prefix="reducer-home-", dir="/tmp"))
    os.chown(home, account.pw_uid, account.pw_gid)
    home.chmod(0o700)
    return home


def visit_files(visit: str, root: Path = GENERATED) -> tuple[dict[str, bytes | None], dict[str, str]]:
    """Read one visit's products. Every path component under generated_output/ is checked with
    lstat before it is used (a link is never followed, not even for a stat), files are opened
    O_NOFOLLOW | O_NONBLOCK and read only when fstat says regular and the size is within
    MAX_FILE_BYTES (isolation.read_regular): a planted link, directory or FIFO fails that file."""
    rel = (visit,)
    if (not _is(root / visit, stat.S_ISDIR) and _is(root / "outputs", stat.S_ISDIR)
            and _is(root / "outputs" / visit, stat.S_ISDIR)):
        rel = ("outputs", visit)  # v1.1 also accepted <output>/outputs/<visit>/
    files, problems = {}, {}
    for name in S.REQUIRED_VISIT_FILES:
        data, why = isolation.read_regular(root, rel + (name,), MAX_FILE_BYTES)
        files[name] = data
        if why:
            problems[name] = why
    return files, problems


def main() -> None:
    _check_verifier_paths()
    refs = load_references()
    account = isolation.account()
    home = _prepare(account)
    if home is None:
        write({"reward": 0.0, "reason": f"{OUTPUT / 'reduce_visit.py'} is missing or not a regular file"})
        return
    run = isolation.run(OUTPUT, COMMAND, home, RUN_LIMIT_S, HERE)
    report = {"exit_code": run.exit_code, "seconds": run.seconds, "timed_out": run.timed_out,
              "processes_killed": run.killed, "stopped_before_run": run.stopped_before,
              "listening_unix_sockets_at_start": run.listening_before, "other_accounts_after_run": run.foreign_after,
              "log_head": run.log_head, "log_tail": run.log_tail}
    if run.foreign_after:
        write({"reward": 0.0, "reason": f"processes of other accounts appeared during the run: {run.foreign_after}", **report})
        return
    if run.timed_out:
        write({"reward": 0.0, "reason": f"reduce_visit.py was still running after {RUN_LIMIT_S:.0f} s", **report})
        return
    if run.exit_code != 0:
        write({"reward": 0.0, "reason": f"reduce_visit.py exited with status {run.exit_code}", **report})
        return
    visits, problems = {}, {}
    for visit, ref in refs.items():
        files, problems[visit] = visit_files(visit)
        visits[visit] = S.score_visit(files, ref)
    os.chown(DIRECT_OUTPUT, account.pw_uid, account.pw_gid)
    command = f"cd '{OUTPUT}' && python reduce_visit.py --input '{DIRECT}' --output '{DIRECT_OUTPUT}'"
    direct = isolation.run(OUTPUT, command, home, DIRECT_LIMIT_S, HERE)
    if direct.foreign_after:
        write({"reward": 0.0, "reason": "other accounts appeared during the direct invocation", **report})
        return
    files, direct_problems = visit_files(control.NAME, DIRECT_OUTPUT)
    checks, details = control.assess(files if direct.exit_code == 0 and not direct.timed_out else {})
    report['single_visit'] = dict(checks=checks, measurements=details, file_problems=direct_problems,
                                  seconds=direct.seconds, timed_out=direct.timed_out, exit_code=direct.exit_code)
    report['before_control'] = S.reward(visits)
    for score in visits.values():
        control.qualify(score, checks)
    reward = S.reward(visits)
    write(finite({
        "reward": reward,
        "unrounded_reward": reward,
        "visit_points": {v: round(s.points, 4) for v, s in visits.items()},
        "visits": {v: {"items": s.items, "notes": s.notes, "file_problems": problems[v]} for v, s in visits.items()},
        **report,
    }))


if __name__ == "__main__":
    main()
