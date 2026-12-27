"""Score the submitted pipeline: its public outputs, a rerun on the hidden plan, and its report.

This separate verifier runs on the Task's own image (the same R 4.3.2, package closure and
OpenBLAS the agent had). ALE restores the nine declared artifacts (the six scripts,
raw_results.csv, summary.csv, report.pdf) at their paths, never links. Everything else comes
from this stage directory (root's alone, 0700): the input copy for the rerun, the hidden plan
and the evaluator's results for both plans (v1.1's reference/: public_raw_results.csv,
expected_summary.csv, fixture_smoke_plan.csv and its raw_results.csv / summary.csv). The score
is 1 when every step passes, else 0 (v1.1's binary score):

1. The nine files are regular files (read without following links), the scripts non-empty.
2. Public raw_results.csv: v1.1's schema, plan, truth and interval rules, then row by row
   against the evaluator's public run (estimate, SE 1e-5; interval ends 1e-4).
   summary.csv: derived from it (1.1e-6) and within v1.1's tolerances of the public summary.
3. Rerun (isolation.py): a fresh scratch tree with input/ (a root-owned copy from this stage
   directory) and output/ holding only the six scripts and the hidden fixture_smoke_plan.csv;
   LTMLE_HIDDEN_SMOKE_DGP_SOURCE points at the copy's DGP. The contract's three commands run
   in fresh R sessions as the account ``rerun``, offline, each within COMMAND_LIMIT_S and all
   three within RERUN_LIMIT_S (v1.1's limits), and each must exit 0. summary.csv is deleted
   after the first command, so the second must write it (v1.1 let 05's copy stand). The root
   parent then reads raw_results.csv, summary.csv and report.pdf from the scratch output/
   without following links: raw checked as in 2 against the hidden reference, summary derived
   from it and within v1.1's tolerances of the hidden summary, report.pdf readable; and the
   third command's return value, described by GROUPS_PROBE, must group the verified results
   by plan sample size (score_outputs.check_groups). Nothing the scripts print is read for the
   score. Before staging the scripts, vary one truth seed and compute both truths with the
   supplied DGP. Only truth, bias and coverage can change; retain all stored fits and intervals.
4. report.pdf (the public one): report_judge.py, a majority of three Judge reviews per point.

Before every command run as an account (the rerun, poppler), the container's desktop and every
process that is not root's are stopped (isolation.quiet_container); a process of another account
found after a run scores 0 with the reason. A failure of the isolation, of this script or of the
staged data is a verifier error, never a 0.
"""

from __future__ import annotations

import csv
import hashlib
import math
import os
import re
import shlex
import shutil
import stat
import sys
import sysconfig
import tempfile
import time
from pathlib import Path

from orbit_verify import judge, write

import isolation
import report_judge
import score_outputs as so

BASE = Path("/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base")
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
SCRIPTS = [
    "02_variance_methods_longitudinal.R",
    "03_simulation_runner_longitudinal.R",
    "04_analysis_functions_longitudinal.R",
    "05_run_full_simulation_longitudinal.R",
    "06_analyze_part2_results_longitudinal.R",
    "06b_analyze_by_sample_size.R",
]
RSCRIPT = "/opt/R/4.3.2/bin/Rscript"
DGP = "LTMLE_Targeted_Bootstrap_Task_INPUT/01_data_generation_longitudinal.R"
TRUTH_PROBE = '''
source(Sys.getenv("LTMLE_HIDDEN_SMOKE_DGP_SOURCE"))
plan <- read.csv("fixture_smoke_plan.csv", stringsAsFactors = FALSE)
stopifnot(all(plan$treatment_effect == "moderate"), all(plan$positivity_violation == "moderate"))
RNGkind("Mersenne-Twister", "Inversion", "Rejection")
for (index in seq_len(nrow(plan))) {
  set.seed(plan$tau_true_seed[index])
  value <- compute_true_effect_mc(n_mc = 100000, tau = plan$tau[index], beta_psi = .5, beta_p = -1)
  cat("truth", index, sprintf("%.17g", value), "\\n")
}
'''
# v1.1's evaluation_contract.json hashes of its reference files, checked at every run.
REFERENCE = {
    "public_plan.csv": "099cc854f88602b4d5b08a9177a8c88eef4902d932a845d59cba48ed7ab16561",
    "public_raw_results.csv": "2cdcf5a9d5745a1e3088901cb654d4fa05115b2b3e4aee2f5a4738a77d7e5fd7",
    "public_summary.csv": "ecdf0e37f7f0a61087f5da9299fc67b882f36e2e6f0ba4f28b1c508610cebed7",
    "hidden_plan.csv": "a5dfc04dbef5284753399ab867f1ce9db3779334101a9a52849a79f0060c25a9",
    "hidden_raw_results.csv": "3402b7f9cb0f3aa9ba4858de00282fc6b8b947f86d966e35201f6342661e7f71",
    "hidden_summary.csv": "5dba52e28a5b9adf95d30a087e465e4ea475c29cb9306fe831f7ef4d8d3cf076",
}
SCRIPT_LIMIT = 4 * 1024 * 1024
RAW_LIMIT = 64 * 1024 * 1024
SUMMARY_LIMIT = 1024 * 1024
COMMAND_LIMIT_S = 1800.0
RERUN_LIMIT_S = 2400.0
COMMANDS = [
    f"{RSCRIPT} 05_run_full_simulation_longitudinal.R",
    f"{RSCRIPT} -e 'source(\"06_analyze_part2_results_longitudinal.R\"); "
    "analyze_part2_results_longitudinal(output_dir = \".\")'",
    f"{RSCRIPT} -e 'source(\"06b_analyze_by_sample_size.R\"); "
    "summary_df <- read.csv(\"summary.csv\", stringsAsFactors = FALSE); "
    "grouped <- analyze_results_by_sample_size(summary_df); stopifnot(length(grouped) >= 1L); "
    "saveRDS(grouped, \"{grouped_rds}\")'",
]
# Run after the three commands, as the account but in a fresh base-R process (Rscript --vanilla,
# no agent code loaded): it reads the value `analyze_results_by_sample_size` returned, serialized
# by the third command above, and describes it for score_outputs.check_groups. 06b can only return
# the object; it cannot write the description itself (review R2: forging groups.tsv scored 1.0).
DESCRIBE = f"{RSCRIPT} --vanilla {{describe}} {{grouped_rds}} {{target}}"
GROUPS_PROBE = (HERE / "describe_groups.R").read_text(encoding="utf-8")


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
    for path in ("/opt/R/4.3.2/bin/Rscript", "/opt/R/4.3.2/lib/R/bin/exec/R",
                 "/opt/R/4.3.2/lib/R/library", "/usr/bin/pdftotext", "/usr/bin/pdftoppm",
                 "/usr/bin/pdfinfo"):
        _root_only(Path(path), "the program")


def _references() -> dict:
    found = {}
    for name, digest in REFERENCE.items():
        data = (ASSETS / "reference" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError(f"staged reference {name} does not have v1.1's hash")
        found[name] = data
    public_plan = so.load_plan(found["public_plan.csv"])
    hidden_plan = so.load_plan(found["hidden_plan.csv"])
    return {
        "public_plan": public_plan,
        "hidden_plan": hidden_plan,
        "public_raw": so.parse_csv(found["public_raw_results.csv"], so.RAW_COLUMNS, "reference"),
        "public_summary": so.parse_csv(found["public_summary.csv"], so.SUMMARY_COLUMNS, "reference"),
        "hidden_raw": so.parse_csv(found["hidden_raw_results.csv"], so.RAW_COLUMNS, "reference"),
        "hidden_summary": so.parse_csv(found["hidden_summary.csv"], so.SUMMARY_COLUMNS, "reference"),
    }


def _check_outputs(raw: bytes, summary: bytes, plan, reference_raw, reference_summary,
                   what: str) -> tuple[str | None, dict]:
    """The checks of raw_results.csv and summary.csv for one plan: (failure or None, details)."""
    details: dict = {}
    try:
        raw_rows = so.parse_csv(raw, so.RAW_COLUMNS, f"{what} raw_results.csv")
        summary_rows = so.parse_csv(summary, so.SUMMARY_COLUMNS, f"{what} summary.csv")
    except so.Invalid as exc:
        return str(exc), details
    truth = {row["scenario"]: float(row["tau_true"]) for row in reference_raw}
    problems = so.validate_raw(raw_rows, plan, truth)
    if problems:
        details["problems"] = problems[:so.MAX_EXAMPLES]
        details["problem_count"] = len(problems)
        return f"{what} raw_results.csv breaks the contract: {problems[0]}", details
    comparison = so.compare_raw(raw_rows, reference_raw)
    details["comparison"] = comparison
    if comparison["mismatches"]:
        return (f"{what} raw_results.csv differs from the evaluator's run in "
                f"{comparison['mismatches']} values: {comparison['examples'][0]}"), details
    problems = so.check_summary(summary_rows, raw_rows, plan, reference_summary, f"{what} summary.csv")
    if problems:
        details["problems"] = problems[:so.MAX_EXAMPLES]
        return problems[0], details
    details["truth"] = truth
    details["derived_summary"] = so.derive_summary(raw_rows, plan)
    return None, details


def _rerun_reference(refs, output, home, tmp, env):
    """Vary only the truth seed, not dataset, fit or resampling seeds, in the existing rerun."""
    first, second = refs["hidden_plan"]
    plan = [first, second | {"tau_true_seed": first["tau_true_seed"] + 1}]
    with (output / "fixture_smoke_plan.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, so.PLAN_COLUMNS)
        writer.writeheader()
        writer.writerows(plan)
    (output / "fixture_smoke_plan.csv").chmod(0o644)
    command = f"{RSCRIPT} --vanilla -e {shlex.quote(TRUTH_PROBE)}"
    run = isolation.run(output, command, home, tmp, 120.0, env)
    values = re.findall(r"^truth (\d+) (\S+) *$", run.log_tail, re.M)
    if run.timed_out or run.exit_code != 0 or [index for index, _ in values] != ["1", "2"]:
        raise RuntimeError("could not compute independent rerun truths from the staged DGP")
    original, changed = (float(value) for _, value in values)
    if (not all(math.isfinite(value) and abs(value) <= 1 for value in (original, changed))
            or abs(original - changed) <= 2 * so.TRUTH_TOLERANCE
            or any(abs(float(row["tau_true"]) - original) > so.TRUTH_TOLERANCE for row in refs["hidden_raw"])):
        raise RuntimeError("rerun truth probe did not reproduce the control and distinguish seeds")
    raw = [row | {"tau_true": str(changed)} if row["scenario"] == second["scenario"] else row
           for row in refs["hidden_raw"]]
    recalculated = {(row["method"], row["scenario"]): row for row in so.derive_summary(raw, plan)}
    summary = [row | {key: recalculated[row["method"], row["scenario"]][key] for key in ("bias", "coverage")}
               if row["scenario"] == second["scenario"] else row for row in refs["hidden_summary"]]
    return plan, raw, summary


def _rerun_pages(root, home, tmp):
    run = isolation.run(root, "/usr/bin/pdfinfo output/report.pdf", home, tmp, 60.0)
    pages = re.search(r"^Pages:\s+(\d+)\s*$", run.log_tail, re.M)
    return int(pages[1]) if not run.timed_out and run.exit_code == 0 and pages else 0


def _owned(path: Path, account, mode: int) -> Path:
    path.mkdir(mode=mode)
    os.chown(path, account.pw_uid, account.pw_gid)
    path.chmod(mode)
    return path


def _rerun(scripts: dict[str, bytes], refs: dict, account) -> tuple[str | None, dict]:
    """Rerun the six scripts on the hidden plan; (failure or None, details)."""
    root = Path(tempfile.mkdtemp(prefix="ltmle-rerun-", dir="/var/tmp"))
    root.chmod(0o755)
    shutil.copytree(ASSETS / "input", root / "input")
    contract = Path("input/public_benchmark/SCIENTIFIC_CONTRACT.md")
    shutil.copyfile(BASE / contract, root / contract)
    for directory, names, files in os.walk(root / "input"):
        os.chmod(directory, 0o755)
        for name in files:
            os.chmod(os.path.join(directory, name), 0o644)
    output = _owned(root / "output", account, 0o755)
    home, tmp, probe = (_owned(root / name, account, 0o700) for name in ("home", "tmp", "probe"))
    env = {"LTMLE_HIDDEN_SMOKE_DGP_SOURCE": str(root / "input" / DGP)}
    plan, reference_raw, reference_summary = _rerun_reference(refs, output, home, tmp, env)
    os.chown(output / "fixture_smoke_plan.csv", account.pw_uid, account.pw_gid)
    for name, data in scripts.items():
        (output / name).write_bytes(data)
        os.chown(output / name, account.pw_uid, account.pw_gid)
    groups_file = probe / "groups.tsv"
    grouped_rds = probe / "grouped.rds"
    describe_script = root / "describe_groups.R"  # root-owned; the account cannot replace it
    describe_script.write_text(GROUPS_PROBE)
    describe_script.chmod(0o644)
    commands = [command.replace("{grouped_rds}", str(grouped_rds)) for command in COMMANDS]
    describe = (DESCRIBE.replace("{describe}", str(describe_script))
                .replace("{grouped_rds}", str(grouped_rds)).replace("{target}", str(groups_file)))
    details: dict = {"commands": [], "distinct_truth_seeds": len({row["tau_true_seed"] for row in plan})}
    started = time.monotonic()
    for index, command in enumerate(commands, start=1):
        if index == 2:  # 06 must write summary.csv itself (v1.1 accepted 05's copy)
            target = output / "summary.csv"
            if os.path.lexists(target):
                if os.path.isdir(target) and not os.path.islink(target):
                    shutil.rmtree(target)
                else:
                    target.unlink()
        left = RERUN_LIMIT_S - (time.monotonic() - started)
        if left <= 0:
            return f"the rerun went past {RERUN_LIMIT_S:.0f} s before command {index}", details
        run = isolation.run(output, command, home, tmp, min(COMMAND_LIMIT_S, left), env)
        details["commands"].append({
            "command": index, "exit_code": run.exit_code, "seconds": run.seconds,
            "timed_out": run.timed_out, "processes_killed": run.killed,
            "log_head": run.log_head, "log_tail": run.log_tail,
        })
        if run.timed_out:
            return f"rerun command {index} was still running at its time limit", details
        if run.exit_code != 0:
            return f"rerun command {index} exited with status {run.exit_code}", details
    details["seconds"] = round(time.monotonic() - started, 1)

    # Describe the serialized return value of analyze_results_by_sample_size() in a fresh base-R
    # process (no agent code loaded), so 06b cannot write the description itself.
    describe_run = isolation.run(output, describe, home, tmp, 120.0, env)
    details["describe"] = {"exit_code": describe_run.exit_code, "timed_out": describe_run.timed_out,
                           "log_tail": describe_run.log_tail[-1000:]}
    if describe_run.timed_out or describe_run.exit_code != 0:
        return "the evaluator could not describe what analyze_results_by_sample_size() returned", details

    def read(name: str, limit: int) -> tuple[bytes | None, str | None]:
        data, why = isolation.read_regular(root, ("output", name), limit)
        return data, (f"after the rerun, {why}".replace(str(root), "<rerun>") if why else None)

    files = {}
    for name, limit in (("raw_results.csv", RAW_LIMIT), ("summary.csv", SUMMARY_LIMIT)):
        files[name], why = read(name, limit)
        if why:
            return why, details
    failure, checked = _check_outputs(files["raw_results.csv"], files["summary.csv"],
                                      plan, reference_raw, reference_summary, "rerun")
    details.update({key: value for key, value in checked.items() if key != "derived_summary"})
    if failure:
        return failure, details
    report, why = read("report.pdf", report_judge.PDF_LIMIT)
    if why:
        return why, details
    if not report:
        return "the rerun left an empty report.pdf", details
    details["report_pages"] = _rerun_pages(root, home, tmp)
    if not details["report_pages"]:
        return "the rerun did not regenerate a readable PDF with at least one page", details
    groups, why = isolation.read_regular(root, ("probe", "groups.tsv"), 1024 * 1024)
    if why:
        return "the evaluator could not describe what analyze_results_by_sample_size() returned", details
    details["groups"] = groups.decode("utf-8", "replace")
    why = so.check_groups(groups, plan, checked["derived_summary"])
    if why:
        return f"rerun 06b: {why}", details
    shutil.rmtree(root, ignore_errors=True)
    return None, details


def _verdict(reward: float, reason: str, **fields) -> None:
    write({"reward": reward, "reason": reason, **fields, **isolation.evidence()})


def main() -> None:
    _check_verifier_paths()
    refs = _references()
    account = isolation.account()

    files: dict[str, bytes] = {}
    for name, limit in [*((script, SCRIPT_LIMIT) for script in SCRIPTS), ("raw_results.csv", RAW_LIMIT),
                        ("summary.csv", SUMMARY_LIMIT), ("report.pdf", report_judge.PDF_LIMIT)]:
        data, why = isolation.read_regular(BASE, ("output", name), limit)
        if why:
            return _verdict(0.0, why, stage="deliverables")
        files[name] = data
    empty = [name for name in SCRIPTS if not files[name].strip()] + \
        [name for name in ("raw_results.csv", "summary.csv", "report.pdf") if not files[name]]
    if empty:
        return _verdict(0.0, f"empty deliverables: {empty}", stage="deliverables")

    failure, public = _check_outputs(files["raw_results.csv"], files["summary.csv"], refs["public_plan"],
                                     refs["public_raw"], refs["public_summary"], "public")
    numbers = {}
    if "comparison" in public:
        numbers["public_raw_mismatches"] = public["comparison"]["mismatches"]
    if failure:
        return _verdict(0.0, failure, stage="public", public=public, **numbers)

    failure, rerun = _rerun({name: files[name] for name in SCRIPTS}, refs, account)
    if "comparison" in rerun:
        numbers["hidden_raw_mismatches"] = rerun["comparison"]["mismatches"]
    if "seconds" in rerun:
        numbers["rerun_seconds"] = rerun["seconds"]
    if rerun.get("commands"):
        numbers["rerun_processes_killed"] = sum(command["processes_killed"] for command in rerun["commands"])
    if failure:
        return _verdict(0.0, failure, stage="rerun", public={"comparison": public["comparison"]},
                        rerun=rerun, **numbers)

    design = [row | {"tau_true": public["truth"][row["scenario"]]} for row in refs["public_plan"]]
    review = report_judge.review(files["report.pdf"], design, public["derived_summary"],
                                 account, judge)
    numbers.update(review["numbers"])
    _verdict(1.0 if review["passed"] else 0.0, review["reason"],
             stage="report" if not review["passed"] else "passed",
             public={"comparison": public["comparison"]}, rerun=rerun, review=review["record"], **numbers)


if __name__ == "__main__":
    try:
        main()
    except isolation.OtherAccounts as escaped:  # only the run can have started them
        write({"reward": 0.0, "reason": str(escaped), "other_accounts_after_run": escaped.processes,
               **isolation.evidence()})
