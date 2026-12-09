"""Score output/results.json with the rebuilt v1.1 scorer (score_outputs.py) and replay Tier 3's
solver, output/tier3_solver.py, in a jail (isolation.py).

As in v1.1's evaluate(), a missing results.json scores 0; so do bytes that are neither UTF-8 (with
or without a byte-order mark) nor UTF-16 with a byte-order mark (v1.1 read UTF-8 only), and
anything json.loads cannot parse (inside the scorer). The scorer reads nothing but this file. Its
report echoes values from the agent's JSON, which may hold NaN, Infinity, huge integers or deep
nesting, so the report is made JSON-safe before it is written; the reward is the scorer's
0 / 0.33 / 0.67 / 1.0. An exception inside the scorer is a verifier error, never a silent 0.

Tier 3 replays. When results.json's tier 3 passes the scorer's checks (tier3_results_json = 1),
Tier 3 also needs tier3's seed to be an integer in [0, 2**32) and output/tier3_solver.py to
reproduce the submission (tier3_replay = 1). The problem spec's contract: the solver starts from
zero regrets and zero cumulative strategy, runs exactly N iterations of external-sampling MCCFR
(one traversal with Player 0 as the update player, then one with Player 1), reports the uniform
strategy where the cumulative weight is zero, and its output depends only on N and the seed. The
verifier runs it twice, each run stopped after REPLAY_LIMIT_S seconds on the verifier's one CPU:

1. ``--iterations <n_iterations> --seed <seed>``: it must exit 0 and write a valid strategy over
   exactly the 504 legal keys, every probability within MATCH_TOL of the submitted one, whose
   recomputed exploitability is below 0.05. This ties the submitted strategy to the solver and
   the declared budget.
2. ``--iterations 1 --seed <seed>``: the same validity, and Player 1's 252 information sets all
   uniform within MATCH_TOL. In iteration 1, Player 1 still has zero regrets whenever its strategy
   enters the average (Player 0's traversal comes first and changes only Player 0's regrets; each
   information set is visited at most once per traversal), so this holds for every CFR variant and
   averaging; a prior on regrets or on the cumulative strategy, such as a full-tree solution put
   in as initial regrets, shows here. Player 0's sets are not checked: under the common
   opponent-node averaging, Player 1's traversal adds Player 0's already updated strategy.

The second run is skipped when the first was stopped (time limit or process cap). Any failure
fails Tier 3 with its reason in the report; a missing or unusable solver is a failure, never a
verifier error.

Isolation (isolation.py, adapted from education_info/marc_remediation_folio_overlay): each run is a
new root-owned directory (0711) at a random name under a root-owned work directory, holding
``program/`` (root's, a copy of tier3_solver.py written before any account process runs) and the
account-owned ``out/`` and ``home/`` (the cwd). ``/opt/python/bin/python3 program/tier3_solver.py
--iterations N --seed S --output out/strategy.json`` runs as the account cfrreplay: no network, no
new privileges, no process but its own (threads are fine; the spec says the solver is one process),
a fixed environment with the agent's thread variables, stdin from /dev/null, its own session. When
it ends, every process of the account is killed, and only then does root open the run directory and
out/ with O_DIRECTORY|O_NOFOLLOW, each through the previous descriptor, and strategy.json through
out's with O_NOFOLLOW|O_NONBLOCK: a regular file owned by cfrreplay, one link, at most
MAX_FILE_BYTES, parsed without trusting it. Nothing the solver prints is read as a result.

Before the first run the container's desktop and every process that is not root's are stopped
(isolation.quiet_container), and a self-test in the same jail (selftest/jail_probe.py) checks what
the jail must deny; a failure there is a verifier error. After every run, once the account's
processes are dead, a process of another account found then can only have come from the run: it is
killed and the reward is 0. Root never writes or changes owners through a path an account process
could have prepared, never imports from a directory the account can write, and the stage
directory's contents are hashed at start and must be unchanged at the end.

Top-level numbers for calibration: tier1, tier2, tier3 (1 when the tier passed, else 0),
tier3_results_json (results.json's tier 3 passes the scorer), tier3_replay (present when that
passed: 1 when the replays pass too), tier3_replay_declared and tier3_replay_one_iteration (once
the solver ran: 1 when that run passed; the second is 0 when it was skipped) and, when the scorer
computed them, tier2_exploitability and tier3_exploitability.
"""

import hashlib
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
import score_outputs as scoring
from score_outputs import decode_submission, score_submission_texts

OUTPUT_DIR = Path("/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output")
OUTPUT = OUTPUT_DIR / "results.json"
SOLVER = "tier3_solver.py"
PYTHON = "/opt/python/bin/python3"  # the agent's python3: the base's 3.12 with NumPy 1.26.4
HERE = Path(__file__).resolve().parent
REPLAY_LIMIT_S = 600.0
MATCH_TOL = 1e-9
MAX_FILE_BYTES = 16 << 20


def json_safe(value, depth=0):
    """A copy that json.dumps(allow_nan=False) accepts: non-finite floats, integers past 2**53 and
    over-long strings become (truncated) strings, NumPy scalars become Python ones, and nesting
    deeper than 8 or lists longer than 20 are cut."""
    if hasattr(value, "item") and not isinstance(value, (list, dict, str)):
        value = value.item()
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value if abs(value) <= 2**53 else f"{str(value)[:40]}... ({len(str(value))} digits)"
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, str):
        return value if len(value) <= 300 else value[:300] + "..."
    if depth >= 8:
        return "(nested too deeply)"
    if isinstance(value, dict):
        items = list(value.items())
        out = {str(key)[:100]: json_safe(item, depth + 1) for key, item in items[:50]}
        if len(items) > 50:
            out["..."] = f"{len(items) - 50} more"
        return out
    if isinstance(value, (list, tuple)):
        out = [json_safe(item, depth + 1) for item in value[:20]]
        if len(value) > 20:
            out.append(f"... {len(value) - 20} more")
        return out
    return str(value)[:300]


def finite_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


# -- the jail's surroundings -----------------------------------------------------------------------

def _root_only(path: Path, what: str) -> None:
    """The verifier's own programs and results must be writable by root alone."""
    info = os.stat(path)
    if info.st_uid != 0 or info.st_mode & 0o002 or (info.st_mode & 0o020 and info.st_gid != 0):
        raise RuntimeError(f"{what} {path} is not root-owned and root-writable only "
                           f"(uid {info.st_uid}, mode {stat.S_IMODE(info.st_mode):o})")


def _check_verifier_paths() -> None:
    HERE.chmod(0o700)
    _root_only(HERE, "the stage directory")
    for program, what in ((sys.executable, "the verifier's interpreter"),
                          (PYTHON, "the solver's interpreter")):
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


def run_program(work: Path, name: str, code: bytes, args: list[str], account, output: str) -> dict:
    """Run ``code`` saved as program/<name> with ``args`` ({out} is the run's output directory) in
    a new run directory; return the outcome and the bytes of out/<output>, if usable."""
    isolation.kill_account(account.pw_uid)
    run_dir = Path(tempfile.mkdtemp(dir=work))
    run_dir.chmod(0o711)
    program_dir, out, home = run_dir / "program", run_dir / "out", run_dir / "home"
    os.mkdir(program_dir, 0o755)
    fd = os.open(program_dir / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        os.write(fd, code)
    finally:
        os.close(fd)
    for folder, mode in ((out, 0o755), (home, 0o700)):
        os.mkdir(folder, 0o700)
        isolation.hand_over(folder, account, mode)
    argv = [PYTHON, str(program_dir / name), *(arg.replace("{out}", str(out)) for arg in args)]
    result = isolation.run(home, argv, home, REPLAY_LIMIT_S)
    data, problem = isolation.read_files(run_dir, (output,), MAX_FILE_BYTES, account.pw_uid,
                                         below=(out.name,))[output]
    shutil.rmtree(run_dir)
    return {"data": data, "file_problem": problem, "exit_code": result.exit_code,
            "timed_out": result.timed_out, "too_many_processes": result.too_many_processes,
            "seconds": result.seconds, "processes_killed": result.killed,
            "log_tail": result.log_tail[-1200:], "foreign": result.foreign_after}


def self_test(work: Path, account) -> None:
    """In the jail, before agent code: what must be denied is denied (selftest/jail_probe.py). A
    failure is a verifier error."""
    code = (HERE / "selftest" / "jail_probe.py").read_bytes()
    outcome = run_program(work, "jail_probe.py", code, ["{out}", str(HERE), str(os.getpid())],
                          account, "probes.json")
    if outcome["foreign"]:
        raise RuntimeError(f"jail self-test: processes of other accounts appeared: "
                           f"{outcome['foreign']}")
    if outcome["data"] is None:
        raise RuntimeError(f"jail self-test wrote no probes.json: {outcome['log_tail'][-800:]}")
    probes = json.loads(outcome["data"])
    failed = [name for name, denied in probes.items() if denied is not True]
    if failed or len(probes) < 23:
        raise RuntimeError(f"jail self-test: not denied: {failed} ({len(probes)} probes)")


# -- the replays -----------------------------------------------------------------------------------

def stopped_reason(outcome: dict) -> str | None:
    if outcome["too_many_processes"]:
        return f"had more than {isolation.MAX_PROCESSES} processes at once and was stopped"
    if outcome["timed_out"]:
        return f"was still running after {REPLAY_LIMIT_S:.0f} s and was stopped"
    if outcome["exit_code"] != 0:
        return f"exited with status {outcome['exit_code']}"
    return None


def written_strategy(outcome: dict):
    """(raw average_strategy, renormalised strategy, None) from a run's strategy.json, or
    (None, None, why not)."""
    if outcome["data"] is None:
        return None, None, f"wrote no usable strategy.json ({outcome['file_problem']})"
    try:
        document = json.loads(decode_submission(outcome["data"]))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return None, None, f"wrote a strategy.json that is not JSON ({str(exc)[:200]})"
    if not isinstance(document, dict) or "average_strategy" not in document:
        return None, None, 'wrote a strategy.json that is not an object with "average_strategy"'
    raw = document["average_strategy"]
    strategy, problem = scoring.check_leduc_strategy(raw)
    if problem:
        return None, None, f"wrote an invalid average_strategy: {problem}"
    return raw, strategy, None


def check_declared(outcome: dict, submitted: dict) -> dict:
    report = {"seconds": outcome["seconds"], "exit_code": outcome["exit_code"]}
    problem = stopped_reason(outcome)
    if problem is None:
        raw, strategy, problem = written_strategy(outcome)
    if problem is None:
        differing, largest, first = 0, 0.0, None
        for key in sorted(raw):
            gap = max(abs(float(a) - float(b)) for a, b in zip(raw[key], submitted[key]))
            if gap > MATCH_TOL:
                differing += 1
                largest = max(largest, gap)
                first = first or key
        exploitability = float(scoring.LeducBestResponse(strategy).compute_exploitability())
        report["exploitability"] = exploitability
        if differing:
            problem = (f"wrote a strategy that differs from results.json's average_strategy at "
                       f"{differing} of 504 information sets, by up to {largest:.3g} (first "
                       f"{first!r}); the tolerance is {MATCH_TOL:g}")
        elif exploitability >= scoring.TIER3_EXPLOITABILITY_MAX:
            problem = f"wrote a strategy whose exploitability {exploitability:.6f} is not below 0.05"
    report.update(passed=problem is None, problem=problem)
    if problem is not None:
        report["log_tail"] = outcome["log_tail"][-600:]
    return report


def check_one_iteration(outcome: dict) -> dict:
    report = {"seconds": outcome["seconds"], "exit_code": outcome["exit_code"]}
    problem = stopped_reason(outcome)
    if problem is None:
        raw, _strategy, problem = written_strategy(outcome)
    if problem is None:
        skewed = [key for key in sorted(raw) if scoring.acting_player(key) == 1
                  and max(abs(float(p) - 1.0 / len(raw[key])) for p in raw[key]) > MATCH_TOL]
        if skewed:
            first = [float(p) for p in raw[skewed[0]]]
            problem = (f"left {len(skewed)} of Player 1's 252 information sets not uniform after "
                       f"one iteration (first {skewed[0]!r}: {first}), so it did not start from "
                       f"zero regrets and zero cumulative strategy")
    report.update(passed=problem is None, problem=problem)
    if problem is not None:
        report["log_tail"] = outcome["log_tail"][-600:]
    return report


def replay_tier3(tier3: dict) -> dict:
    """Run the submitted solver twice (see the module docstring); {"passed", "problem", ...}."""
    problems = []
    seed = scoring._as_int(tier3.get("seed"))
    if seed is None or not 0 <= seed < 2**32:
        problems.append("tier3's seed is missing or not an integer in [0, 2**32)")
    solver, why = isolation.read_files(OUTPUT_DIR, (SOLVER,), MAX_FILE_BYTES, None)[SOLVER]
    if solver is None:
        problems.append(f"output/{SOLVER} is {why}")
    elif not solver.strip():
        problems.append(f"output/{SOLVER} is empty")
    if problems:
        return {"passed": False, "problem": "; ".join(problems)}
    iterations = scoring._as_int(tier3["n_iterations"])
    account = isolation.account()
    report = {"seed": seed, "n_iterations": iterations,
              "desktop_stopped": isolation.quiet_container()}
    work = Path(tempfile.mkdtemp(prefix="cfrv-", dir="/tmp"))
    work.chmod(0o711)
    runs = {}
    try:
        self_test(work, account)
        args = ["--seed", str(seed), "--output", "{out}/strategy.json"]
        runs["declared"] = run_program(work, SOLVER, solver,
                                       ["--iterations", str(iterations), *args], account, "strategy.json")
        declared = runs["declared"]
        if not (declared["foreign"] or declared["timed_out"] or declared["too_many_processes"]):
            runs["one_iteration"] = run_program(work, SOLVER, solver, ["--iterations", "1", *args],
                                                account, "strategy.json")
    finally:
        isolation.kill_account(account.pw_uid)
        shutil.rmtree(work, ignore_errors=True)
    foreign = {name: run["foreign"] for name, run in runs.items() if run["foreign"]}
    if foreign:
        return {**report, "passed": False, "foreign": foreign,
                "problem": f"processes of other accounts appeared during a replay: {foreign}"}
    report["declared"] = check_declared(runs["declared"], tier3["average_strategy"])
    problems = []
    if not report["declared"]["passed"]:
        problems.append(f"--iterations {iterations}: the solver {report['declared']['problem']}")
    if "one_iteration" in runs:
        report["one_iteration"] = check_one_iteration(runs["one_iteration"])
        if not report["one_iteration"]["passed"]:
            problems.append(f"--iterations 1: the solver {report['one_iteration']['problem']}")
    else:
        report["one_iteration"] = {"passed": False,
                                   "problem": "not run: the declared run was stopped"}
    report.update(passed=not problems, problem="; ".join(problems) or None)
    return report


def main() -> None:
    _check_verifier_paths()
    before = _stage_digest()
    if not OUTPUT.is_file():
        write({"reward": 0.0, "tier1": 0, "tier2": 0, "tier3": 0, "error": f"missing {OUTPUT}"})
        return
    try:
        text = decode_submission(OUTPUT.read_bytes())
    except UnicodeDecodeError as exc:
        error = f"results.json is neither UTF-8 nor UTF-16 with a byte-order mark: {exc}"
        write({"reward": 0.0, "tier1": 0, "tier2": 0, "tier3": 0, "error": error})
        return
    result = score_submission_texts(text)
    tier3_passed, replay = result.tier3_passed, None
    if result.tier3_passed:
        replay = replay_tier3(json.loads(text)["tier3"])
        tier3_passed = replay["passed"]
        result.details["tier3"]["replay"] = replay
    if _stage_digest() != before:
        raise RuntimeError(f"the stage directory {HERE} changed while the verifier ran")
    record = {
        "reward": scoring.reward_for(result.tier1_passed, result.tier2_passed, tier3_passed),
        "tier1": int(result.tier1_passed),
        "tier2": int(result.tier2_passed),
        "tier3": int(tier3_passed),
        "tier3_results_json": int(result.tier3_passed),
    }
    if replay is not None:
        record["tier3_replay"] = int(replay["passed"])
        for run in ("declared", "one_iteration"):
            if run in replay:
                record[f"tier3_replay_{run}"] = int(replay[run]["passed"])
        if replay.get("foreign"):
            record["reward"] = 0.0
            record["error"] = replay["problem"]
    for tier in ("tier2", "tier3"):
        detail = result.details.get(tier)
        exploitability = finite_number(detail.get("exploitability")) if isinstance(detail, dict) else None
        if exploitability is not None:
            record[f"{tier}_exploitability"] = exploitability
    record["details"] = json_safe(result.details)
    write(record)


if __name__ == "__main__":
    main()
