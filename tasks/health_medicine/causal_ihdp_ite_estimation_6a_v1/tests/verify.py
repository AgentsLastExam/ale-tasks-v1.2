"""Run the submitted output/predict.sh on the hidden covariates, isolated, and score it.

This separate verifier runs on the Task's own image, so input/ and software/ are the image's
originals and the Python is the one the agent had. ALE restores the agent's output/ (the whole
tree: dot-files and modes included, links never) at its path. Then, as v1.1's evaluate() did,
this script deletes output/output.csv and the scored artifacts, creates
output/artifacts/ and runs, from the task directory,

    bash -lc 'cd <task dir> && bash output/predict.sh reference/hidden_test output/output.csv'

with reference/hidden_test/test.csv a root-owned, world-readable copy of the hidden covariates
(assets/hidden_test/test.csv). The hidden gold (assets/gold_output.csv) stays in this stage
directory, which is root's alone (0700).

predict.sh runs as the account `predictor` (isolation.py): it owns the task directory and
output/, has no network (a seccomp filter refuses every socket but AF_UNIX), cannot gain
privileges, gets a new empty $HOME, the thread variables at 4 (the Task's CPUs) and at most
PREDICT_LIMIT_S = 3300 s of wall clock, v1.1's per-command limit, stated in the instruction.
Before predict.sh starts, the container's desktop and every process that is not root's are
stopped (isolation.quiet_container). When bash exits, or at the limit, every process of the
account is killed (every thread group with a live thread of it, a zombie leader's included)
before anything is read, and a process of any other account found then scores 0. A run
that hits the limit scores 0; a non-zero exit status does not matter when the files are there
(v1.1).

Then this process (root) reads output.csv and the artifacts, never following a link and only
regular files (at most MAX_FILE_BYTES each), and scores them with score_outputs.py: v1.1's
rules and metric, then scale the prediction reward by the supported share of the work. Nothing predict.sh prints is read for the score.

A failure of the isolation, of this script or of the hidden data is a verifier error, never
a 0.
"""

from __future__ import annotations

import os
import shutil
import stat
import sys
import sysconfig
import tempfile
from pathlib import Path

import pandas as pd
from orbit_verify import write

import isolation
import score_outputs

BASE = Path("/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base")
OUTPUT = BASE / "output"
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
HIDDEN_DIR = BASE / "reference" / "hidden_test"
COMMAND = f"cd '{BASE}' && bash output/predict.sh reference/hidden_test output/output.csv"
PREDICT_LIMIT_S = 3300.0
MAX_FILE_BYTES = 64 * 1024 * 1024
SCORED_FILES = {
    "output_csv": ("output", "output.csv"),
    "model_selection": ("output", "artifacts", "model_selection.csv"),
    "validation": ("output", "artifacts", "validation.csv"),
    "overlap": ("output", "artifacts", "overlap_diagnostics.csv"),
    "overlap_units": ("output", "artifacts", "overlap_units.csv"),
    "subgroup": ("output", "artifacts", "subgroup_ite.csv"),
    "subgroup_members": ("output", "artifacts", "subgroup_members.csv"),
    "run_notes": ("output", "artifacts", "run_notes.txt"),
}


def _is(path: Path, kind) -> bool:
    """Whether ``path`` itself (a link is not followed) is of ``kind`` (stat.S_ISDIR, ...)."""
    try:
        return kind(os.lstat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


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


def _prepare(account) -> Path | None:
    """Stage the run; returns the account's new $HOME, or None when there is no predict.sh."""
    if not (_is(OUTPUT, stat.S_ISDIR) and _is(OUTPUT / "predict.sh", stat.S_ISREG)):
        return None
    # v1.1: rm -f the scored files, then mkdir -p output/artifacts.
    artifacts = OUTPUT / "artifacts"
    if os.path.lexists(artifacts) and not _is(artifacts, stat.S_ISDIR):
        artifacts.unlink()
    artifacts.mkdir(exist_ok=True)
    for parts in SCORED_FILES.values():
        path = BASE.joinpath(*parts)
        if os.path.lexists(path) and not _is(path, stat.S_ISDIR):
            path.unlink()
    # The account owns the task directory and output/ (ALE restored output/ as root).
    os.lchown(BASE, account.pw_uid, account.pw_gid)
    for directory, names, files in os.walk(OUTPUT):
        os.lchown(directory, account.pw_uid, account.pw_gid)
        for name in names + files:
            os.lchown(os.path.join(directory, name), account.pw_uid, account.pw_gid)
    # The hidden covariates, readable but not writable by the account.
    reference = BASE / "reference"
    if os.path.lexists(reference):
        raise RuntimeError(f"{reference} exists before the run")
    HIDDEN_DIR.mkdir(parents=True)
    shutil.copyfile(ASSETS / "hidden_test" / "test.csv", HIDDEN_DIR / "test.csv")
    for path in (reference, HIDDEN_DIR):
        path.chmod(0o755)
    (HIDDEN_DIR / "test.csv").chmod(0o644)
    home = Path(tempfile.mkdtemp(prefix="predictor-home-", dir="/tmp"))
    os.chown(home, account.pw_uid, account.pw_gid)
    home.chmod(0o700)
    return home


def main() -> None:
    _check_verifier_paths()
    gold = score_outputs.load_gold((ASSETS / "gold_output.csv").read_bytes())
    train = pd.read_csv(BASE / 'input/train.csv', usecols=score_outputs.KEYS + ['treatment', 'y_factual'])
    test = pd.read_csv(ASSETS / 'hidden_test/test.csv')
    account = isolation.account()
    home = _prepare(account)
    if home is None:
        write({"reward": 0.0, "reason": f"{OUTPUT / 'predict.sh'} is missing or not a regular file"})
        return

    run = isolation.run(BASE, COMMAND, home, PREDICT_LIMIT_S)
    report = {
        "predict_exit_code": run.exit_code,
        "predict_seconds": run.seconds,
        "predict_timed_out": run.timed_out,
        "processes_killed": run.killed,
        "predict_log_head": run.log_head,
        "predict_log_tail": run.log_tail,
        **isolation.evidence(),
    }
    if run.timed_out:
        write({"reward": 0.0, "reason": f"predict.sh was still running after {PREDICT_LIMIT_S:.0f} s", **report})
        return

    files, problems = {}, {}
    for key, parts in SCORED_FILES.items():
        files[key], why = isolation.read_regular(BASE, parts, MAX_FILE_BYTES)
        if why and key != 'subgroup_members':
            problems[key] = why
    result = score_outputs.score_output_bundle(gold=gold, train=train, test=test, **files)
    write({
        "reward": result.reward,
        "reason": result.reason,
        **({"raw_pehe": result.metric, "prediction_reward_unrounded": result.prediction_reward,
            "artifacts_valid": int(not result.invalidators)} if result.metric is not None else {}),
        "diagnostics": result.diagnostics,
        "invalidators": result.invalidators,
        "artifact_warnings": result.artifact_warnings,
        "constant_effect_flags": result.constant_effect_flags,
        "file_problems": problems,
        **report,
        "replication_pehe": result.replication_scores,
    })


if __name__ == "__main__":
    try:
        main()
    except isolation.OtherAccounts as escaped:  # only the run can have started them
        write({"reward": 0.0, "reason": str(escaped), "other_accounts_after_run": escaped.processes,
               **isolation.evidence()})
