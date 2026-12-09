"""Score the submitted controller by replaying it on the hidden July 26-28 trace.

The agent's canonical_baseline.csv ends on July 25. assets/canonical_baseline.csv is v1.1's
full July 1-28 trace; its first 2400 rows are the agent's file byte for byte. benchmark_driver.py
here is a copy of the driver the agent sees, and this script runs its policy loop unchanged on
the 28-day trace: fit_model once on July 1-20 (identical rows to the agent's), the one-step
predictions on July 21-25, the energy-saving pass over July 1-28, then the demand-response pass
over July 1-28. The controller runs in a process of its own as an unprivileged account
(replay.py); it receives only the driver's arguments and returns only floats. During the replay
the shared writable directories are root-only, so it can write only to its own directory, which
a watchdog holds to DISK_LIMIT_BYTES and ENTRY_LIMIT; each file is held to FILE_SIZE_LIMIT_BYTES
and its account to PROCESS_LIMIT processes and threads. The plant, the trajectories and every
metric are computed here. The files the agent wrote in output/ are not read, except
results_summary.json for the reporting credit.

Evaluation days: July 26, 27 and 28 (baseline cooling 33.2, 35.4 and 14.3 kWh). Metrics per day
are the driver's _metrics on that day's 96 steps.

Reward (v1.1's weights and sub-weights):
- 0 when input/controller.py is missing, not a regular file or the unimplemented starter (this
  verifier runs on the solver's image, which holds the starter there, so a controller.py that was
  deleted or made a link, which is not collected, leaves the starter); when the replay fails (an
  exception, a non-finite prediction, an action other than 0.0, 0.1 or 0.3 kg/s, a crash, or the
  whole replay over REPLAY_LIMIT_S, its directory over DISK_LIMIT_BYTES or ENTRY_LIMIT, or an
  error from the address-space, file-size or process limits that the controller does not
  handle); when either policy's mean daily discomfort over the evaluation days is over its
  limit (energy saving 4.0 K h/day, demand response 8.5 K h/day: v1.1's comfort targets); or
  when v1.1's gates fail on the evaluation-day totals (both policies cheaper than the baseline,
  the demand-response policy's on-peak load below the baseline's).
- Otherwise 0.20 for the replay, 0.15 x the one-step-prediction score (v1.1's step function of
  the July 21-25 MAE: <= 0.5 K 1, <= 1.0 K 0.85, <= 1.5 K 0.65, <= 2.5 K 0.25, else 0),
  0.25 x energy saving (0.55 cost, 0.25 cooling energy, 0.20 comfort), 0.30 x demand response
  (0.55 on-peak load, 0.25 cost, 0.20 comfort) and 0.10 for a results_summary.json with a
  narrative.
- Cost, cooling and on-peak sub-scores are v1.1's linear ratios, computed for each evaluation day
  against that day's baseline and averaged over the three days. Full credit up to the target,
  falling linearly to 0 at twice the target; the cost targets have v1.1's 5% slack. Targets:
  energy-saving cost 0.654354 x the day's baseline cost, cooling energy 0.85 x baseline,
  demand-response on-peak electric load 0.55 x baseline, demand-response cost 0.518186 x
  baseline cost. The two cost fractions are v1.1's absolute targets ($0.4546 and $0.36) divided
  by the July 28 baseline cost on this plant ($0.694731), computed here from the trace.
- Comfort sub-scores are v1.1's ratio on the mean daily discomfort against the same limits, so
  they are full whenever the limits hold.
- The narrative: results_summary.json is a regular file of at most 8 MB that parses as JSON
  (UTF-8, a byte-order mark allowed) and holds at least 20 words in string values other than
  the two descriptive strings the driver writes itself. Its numbers are not checked.

A failure of the runner or of this script is a verifier error, never a 0.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import shutil
import stat
from pathlib import Path

import pandas as pd
from orbit_verify import write

from replay import ControllerFailure, RemoteController

BASE = Path("/media/user/data/agenthle/engineering/mpc_control_building_v1/base")
CONTROLLER = BASE / "input" / "controller.py"
SUMMARY = BASE / "output" / "results_summary.json"
HERE = Path(__file__).resolve().parent
TRACE = HERE / "assets" / "canonical_baseline.csv"
EVAL_ROOT = Path("/opt/mpc-replay")
CHILD_USER = "controller"

VISIBLE_DAYS = 25
EVAL_DAYS = (26, 27, 28)
THREADS = 4  # the Task's CPUs; the agent's image sets the same thread variables
REPLAY_LIMIT_S = 1200.0
MEMORY_LIMIT_BYTES = 8 * 1024 ** 3
PROCESS_LIMIT = 64  # processes and threads of the controller account (RLIMIT_NPROC)
FILE_SIZE_LIMIT_BYTES = 256 * 1024 ** 2  # RLIMIT_FSIZE
DISK_LIMIT_BYTES = 1024 ** 3  # the controller's own directory, checked every 0.5 s
ENTRY_LIMIT = 100_000
# Writable by every account in this image; root-only while the controller runs.
SHARED_WRITABLE = ("/tmp", "/var/tmp", "/run/lock", "/dev/shm", "/dev/mqueue")
MAX_CONTROLLER_BYTES = 16 * 1024 ** 2
# v1.1's input/controller.py, the unimplemented starter
STARTER_SHA256 = "095e0719eb61406a8a5d2288ce80eb66a74f0647b78ac4ce0b203d3e45c52755"
MAX_SUMMARY_BYTES = 8 * 1024 ** 2

ES_DISCOMFORT_LIMIT = 4.0
DR_DISCOMFORT_LIMIT = 8.5
V11_ES_COST_TARGET = 0.4546
V11_DR_COST_TARGET = 0.36
NARRATIVE_MIN_WORDS = 20


def _load_driver():
    spec = importlib.util.spec_from_file_location("benchmark_driver_copy",
                                                  HERE / "benchmark_driver.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_regular(path: Path, limit: int) -> tuple[bytes | None, str | None]:
    """Read a collected file without following links or blocking on a FIFO."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, f"{path} is missing"
    if not stat.S_ISREG(info.st_mode):
        return None, f"{path} is not a regular file"
    if info.st_size > limit:
        return None, f"{path} is larger than {limit} bytes"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None, f"{path} is not a regular file"
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                return None, f"{path} is larger than {limit} bytes"
            chunks.append(chunk)
    finally:
        os.close(fd)
    return b"".join(chunks), None


def _ratio(value: float, target: float, slack: float = 0.0) -> float:
    """v1.1's _score_ratio(better="lower")."""
    if target <= 0:
        return 0.0
    if value <= target * (1.0 + slack):
        return 1.0
    return max(0.0, 1.0 - (value - target) / target)


def _rc_score(mae: float) -> float:
    """v1.1's _rc_score on the July 21-25 MAE."""
    if mae <= 0.5:
        return 1.0
    if mae <= 1.0:
        return 0.85
    if mae <= 1.5:
        return 0.65
    if mae <= 2.5:
        return 0.25
    return 0.0


def _narrative_words(driver_strings: set[str]) -> tuple[int, str | None]:
    data, problem = _read_regular(SUMMARY, MAX_SUMMARY_BYTES)
    if data is None:
        return 0, problem
    try:
        document = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return 0, f"results_summary.json does not parse: {type(exc).__name__}"
    words, stack = 0, [document]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str) and item.strip() not in driver_strings:
            words += len(item.split())
    if words < NARRATIVE_MIN_WORDS:
        return words, (f"results_summary.json has {words} words of narrative, "
                       f"fewer than {NARRATIVE_MIN_WORDS}")
    return words, None


def _day(df: pd.DataFrame, day: int) -> pd.DataFrame:
    return df.iloc[(day - 1) * 96: day * 96]


def _prepare_eval_root() -> Path:
    if EVAL_ROOT.exists():
        shutil.rmtree(EVAL_ROOT)
    EVAL_ROOT.mkdir(parents=True)
    os.chown(EVAL_ROOT, 0, 0)
    EVAL_ROOT.chmod(0o711)
    runner = EVAL_ROOT / "replay.py"
    shutil.copyfile(HERE / "replay.py", runner)
    os.chown(runner, 0, 0)
    runner.chmod(0o644)
    return runner


def _lock_shared_dirs() -> dict[str, int]:
    """Make the shared writable directories root-only; return their modes to restore."""
    modes = {}
    for name in SHARED_WRITABLE:
        try:
            info = os.lstat(name)
        except FileNotFoundError:
            continue
        if stat.S_ISDIR(info.st_mode):
            modes[name] = stat.S_IMODE(info.st_mode)
            os.chmod(name, 0o755)
    return modes


def _round(values: dict) -> dict:
    return {key: round(value, 6) for key, value in values.items()}


def main() -> None:
    source, problem = _read_regular(CONTROLLER, MAX_CONTROLLER_BYTES)
    if source is None:
        write({"reward": 0.0, "error": problem})
        return
    if hashlib.sha256(source).hexdigest() == STARTER_SHA256:
        # This verifier runs on the solver's image, which holds the starter at the same path: a
        # controller.py that was deleted or replaced by a link (links are not collected) leaves it.
        write({"reward": 0.0, "error": "input/controller.py is the unimplemented starter: "
                                        "unchanged, or not collected (missing or a link)"})
        return

    drv = _load_driver()
    drv.TRACE_ROWS = 28 * 96
    baseline = drv._canonical_columns(pd.read_csv(TRACE))
    driver_strings = {"July 1 through July 25 at 15-minute intervals; metrics are for July 25",
                      "deterministic EnergyPlus-generated closed-loop benchmark trace"}

    runner = _prepare_eval_root()
    remote = RemoteController(source, runner=runner, user=CHILD_USER, threads=THREADS,
                              memory_limit_bytes=MEMORY_LIMIT_BYTES, time_limit_s=REPLAY_LIMIT_S,
                              workdir_root=EVAL_ROOT, process_limit=PROCESS_LIMIT,
                              file_size_limit_bytes=FILE_SIZE_LIMIT_BYTES,
                              disk_limit_bytes=DISK_LIMIT_BYTES, entry_limit=ENTRY_LIMIT)
    shared_modes = _lock_shared_dirs()
    stage = "load"
    try:
        remote.start()
        stage = "fit_model"
        model = remote.fit_model(drv._training_rows(baseline))
        stage = "validation"
        validation = drv._model_validation(remote, model, baseline)
        stage = "energy_saving"
        energy, _ = drv._simulate_policy(remote, model, baseline, "energy_saving")
        stage = "demand_response"
        demand, _ = drv._simulate_policy(remote, model, baseline, "demand_response")
    except ControllerFailure as exc:
        seconds, memory = remote.elapsed(), remote.memory_peak_mib()
        remote.close()
        write({"reward": 0.0, "error": f"replay failed in {stage}: {exc}",
               "replay_seconds": round(seconds, 3), "calls": remote.calls,
               "controller_memory_mib": memory,
               "controller_disk_peak_mib": round(remote.disk_peak_bytes / 2 ** 20, 1)})
        return
    finally:
        seconds = remote.elapsed()
        memory = remote.memory_peak_mib()
        remote.close()
        shutil.rmtree(EVAL_ROOT, ignore_errors=True)
        for name, mode in shared_modes.items():
            os.chmod(name, mode)

    # Fractions of each day's baseline cost: v1.1's absolute targets over its July 28 baseline.
    july28_cost = drv._metrics(_day(baseline, 28))["cost_usd"]
    es_fraction = V11_ES_COST_TARGET / july28_cost
    dr_fraction = V11_DR_COST_TARGET / july28_cost

    raw = {day: {"baseline": drv._metrics(_day(baseline, day)),
                 "energy_saving": drv._metrics(_day(energy, day)),
                 "demand_response": drv._metrics(_day(demand, day))} for day in EVAL_DAYS}
    es_cost, es_cool, dr_peak, dr_cost = [], [], [], []
    for day in EVAL_DAYS:
        b, e, r = raw[day]["baseline"], raw[day]["energy_saving"], raw[day]["demand_response"]
        es_cost.append(_ratio(e["cost_usd"], es_fraction * b["cost_usd"], slack=0.05))
        es_cool.append(_ratio(e["cooling_kwh"], 0.85 * b["cooling_kwh"]))
        dr_peak.append(_ratio(r["peak_hour_avg_kw"], 0.55 * b["peak_hour_avg_kw"]))
        dr_cost.append(_ratio(r["cost_usd"], dr_fraction * b["cost_usd"], slack=0.05))

    def mean(values):
        return sum(values) / len(values)

    def total(policy: str, key: str) -> float:
        return sum(raw[day][policy][key] for day in EVAL_DAYS)

    es_discomfort = total("energy_saving", "discomfort_dh") / len(EVAL_DAYS)
    dr_discomfort = total("demand_response", "discomfort_dh") / len(EVAL_DAYS)
    mae, rmse = validation["mae_test"], validation["rmse_test"]
    narrative_words, narrative_problem = _narrative_words(driver_strings)

    failed = []
    if es_discomfort > ES_DISCOMFORT_LIMIT:
        failed.append(f"energy-saving discomfort {es_discomfort:.3f} K h/day "
                      f"is over {ES_DISCOMFORT_LIMIT}")
    if dr_discomfort > DR_DISCOMFORT_LIMIT:
        failed.append(f"demand-response discomfort {dr_discomfort:.3f} K h/day "
                      f"is over {DR_DISCOMFORT_LIMIT}")
    if total("energy_saving", "cost_usd") >= total("baseline", "cost_usd"):
        failed.append("the energy-saving policy does not cost less than the baseline")
    if total("demand_response", "cost_usd") >= total("baseline", "cost_usd"):
        failed.append("the demand-response policy does not cost less than the baseline")
    if total("demand_response", "peak_hour_avg_kw") >= total("baseline", "peak_hour_avg_kw"):
        failed.append("the demand-response policy does not reduce the on-peak load "
                      "below the baseline")

    components = {
        "replay": 0.20,
        "prediction": 0.15 * _rc_score(mae),
        "energy_saving": 0.25 * (0.55 * mean(es_cost) + 0.25 * mean(es_cool)
                                 + 0.20 * _ratio(es_discomfort, ES_DISCOMFORT_LIMIT)),
        "demand_response": 0.30 * (0.55 * mean(dr_peak) + 0.25 * mean(dr_cost)
                                   + 0.20 * _ratio(dr_discomfort, DR_DISCOMFORT_LIMIT)),
        "report": 0.10 if narrative_problem is None else 0.0,
    }
    reward = 0.0 if failed else min(1.0, max(0.0, sum(components.values())))
    result = {
        "reward": reward,
        "failed": failed,
        "components": _round(components),
        "sub_scores": {
            "energy_saving_cost": [round(v, 6) for v in es_cost],
            "energy_saving_cooling": [round(v, 6) for v in es_cool],
            "demand_response_on_peak": [round(v, 6) for v in dr_peak],
            "demand_response_cost": [round(v, 6) for v in dr_cost],
        },
        "energy_saving_discomfort_dh_per_day": round(es_discomfort, 6),
        "demand_response_discomfort_dh_per_day": round(dr_discomfort, 6),
        "validation_mae": round(mae, 6) if math.isfinite(mae) else str(mae),
        "validation_rmse": round(rmse, 6) if math.isfinite(rmse) else str(rmse),
        "cost_fractions": {"energy_saving": round(es_fraction, 6),
                           "demand_response": round(dr_fraction, 6)},
        "narrative_words": narrative_words,
        "report_problem": narrative_problem,
        "days": {f"July {day}": {policy: _round(values) for policy, values in raw[day].items()}
                 for day in EVAL_DAYS},
        "replay_seconds": round(seconds, 3),
        "calls": remote.calls,
        "controller_memory_mib": memory,
        "controller_disk_peak_mib": round(remote.disk_peak_bytes / 2 ** 20, 1),
    }
    write(result)


if __name__ == "__main__":
    main()
