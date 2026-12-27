"""Score the submitted controller by replaying it on the hidden July 26-28 trace.

The agent's canonical_baseline.csv ends on July 25. assets/canonical_baseline.csv is v1.1's
full July 1-28 trace; its first 2400 rows are the agent's file byte for byte. benchmark_driver.py
here is a copy of the driver the agent sees, and this script runs its policy loop unchanged on
the 28-day trace, independently for each policy. Prediction and the original 25-day
development run have their own passes. Each starts with fit_model on July 1-20.
The controller runs in a process of its own as an unprivileged account
(replay.py); the runner also samples executed source lines during policy calls. During the replay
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
- Otherwise 0.10 for replay and 0.05 per policy for predictive control, assessed on
  controller source and samples of actual decisions. 0.15 x the one-step-prediction score (v1.1's step function of
  the July 26-27 MAE: <= 0.5 K 1, <= 1.0 K 0.85, <= 1.5 K 0.65, <= 2.5 K 0.25, else 0),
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
- Report credit requires accurate development metrics and a substantive interpretation
  grounded in the controller and the separate 25-day replay, not the longer trace.

A failure of the runner or of this script is a verifier error, never a 0.
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
import os
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
from orbit_verify import write

from method import assess_method
from replay import ControllerFailure, RemoteController, StartupTimeout
from reporting import assess_report, parse_report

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
POLICIES = ("energy_saving", "demand_response")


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
    """v1.1's proficiency tiers on held-out MAE."""
    if mae <= 0.5:
        return 1.0
    if mae <= 1.0:
        return 0.85
    if mae <= 1.5:
        return 0.65
    if mae <= 2.5:
        return 0.25
    return 0.0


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


@contextmanager
def _pass(source, stats):
    remaining = REPLAY_LIMIT_S - stats['replay_seconds']
    if remaining <= 0:
        raise ControllerFailure('replay time limit exceeded')
    runner = _prepare_eval_root()
    remote = RemoteController(source, runner=runner, user=CHILD_USER, threads=THREADS,
                              memory_limit_bytes=MEMORY_LIMIT_BYTES, time_limit_s=remaining,
                              workdir_root=EVAL_ROOT, process_limit=PROCESS_LIMIT,
                              file_size_limit_bytes=FILE_SIZE_LIMIT_BYTES,
                              disk_limit_bytes=DISK_LIMIT_BYTES, entry_limit=ENTRY_LIMIT)
    modes = _lock_shared_dirs()
    modes[BASE] = stat.S_IMODE(BASE.stat().st_mode)
    try:
        BASE.chmod(0o700)
        try:
            remote.start()
        except StartupTimeout as exc:
            if stats['calls']:
                raise ControllerFailure('shared replay budget exhausted during startup') from exc
            raise
        yield remote
    finally:
        stats['replay_seconds'] += remote.elapsed()
        stats['calls'] += remote.calls
        stats['controller_disk_peak_mib'] = max(stats['controller_disk_peak_mib'],
                                                round(remote.disk_peak_bytes / 2 ** 20, 1))
        peaks = stats['controller_memory_mib']
        for key, value in remote.memory_peak_mib().items():
            peaks[key] = max(value, peaks.get(key, 0))
        remote.close()
        shutil.rmtree(EVAL_ROOT)
        for name, mode in modes.items():
            os.chmod(name, mode)


def _stats():
    return dict(replay_seconds=0.0, calls=0, controller_memory_mib={}, controller_disk_peak_mib=0)


def _replay(drv, baseline, source, stats):
    training = drv._training_rows(baseline)
    traces = {}
    samples = {}
    for mode in (*POLICIES, 'prediction'):
        try:
            with _pass(source, stats) as remote:
                model = remote.fit_model(training)
                if mode == 'prediction':
                    validation = drv._model_validation(remote, model, baseline,
                                                       start=25 * 96, end=27 * 96)
                else:
                    traces[mode], _ = drv._simulate_policy(remote, model, baseline, mode)
                    samples[mode] = remote.samples
        except ControllerFailure as exc:
            raise ControllerFailure(f'{mode}: {exc}') from exc
    return traces['energy_saving'], traces['demand_response'], validation, samples


def _development(drv, baseline, source, stats):
    visible = baseline.iloc[:VISIBLE_DAYS * 96]
    traces = {'baseline': visible}
    with _pass(source, stats) as remote:
        model = remote.fit_model(drv._training_rows(visible))
        validation = drv._model_validation(remote, model, visible)
        for mode in POLICIES:
            traces['mpc_' + mode], _ = drv._simulate_policy(remote, model, visible, mode)
    facts = {'model_validation': validation, 'metrics': {}, 'july_25': {}}
    for label, frame in traces.items():
        day = frame.tail(96)
        facts['metrics'][label] = drv._metrics(day)
        facts['july_25'][label] = {
            'cooling_kw': (day.cooling_w.abs() / 1000).round(3).tolist(),
            'zone_minus_setpoint_k': (day.t_zone - day.setpoint).round(3).tolist(),
        }
    return facts


def _report(drv, baseline, source):
    data, problem = _read_regular(SUMMARY, MAX_SUMMARY_BYTES)
    if data is None:
        return {'problem': problem}
    document, words, problem = parse_report(data)
    if problem:
        return {'problem': problem, 'words': words}
    stats = _stats()
    try:
        facts = _development(drv, baseline, source, stats)
    except ControllerFailure as exc:
        return {'problem': f'development replay failed: {exc}', 'replay': stats}
    if not all(math.isfinite(value) for value in facts['model_validation'].values()):
        return {'problem': 'non-finite development error', 'replay': stats}
    return {**assess_report(document, source, facts), 'words': words, 'replay': stats,
            'development_metrics': facts['metrics'], 'development_validation': facts['model_validation']}


def _comparisons(raw):
    def total(label, key):
        return sum(day[label][key] for day in raw.values())

    return {mode: _round({
        'total_cost_usd': total(mode, 'cost_usd'),
        'cost_saved_pct': 100 * (1 - total(mode, 'cost_usd') / total('baseline', 'cost_usd')),
        'cooling_saved_pct': 100 * (1 - total(mode, 'cooling_kwh') / total('baseline', 'cooling_kwh')),
        'peak_avg_kw_reduction': (total('baseline', 'peak_hour_avg_kw') -
                                  total(mode, 'peak_hour_avg_kw')) / len(raw),
        'discomfort_change_dh_per_day': (total(mode, 'discomfort_dh') -
                                         total('baseline', 'discomfort_dh')) / len(raw),
    }) for mode in POLICIES}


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
    stats = _stats()
    try:
        energy, demand, validation, samples = _replay(drv, baseline, source, stats)
    except ControllerFailure as exc:
        write({"reward": 0.0, "error": f"replay failed in {exc}", **stats})
        return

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

    method = {'problem': 'not assessed: feasibility gate failed'} if failed else assess_method(source, samples)
    report = {'problem': 'not assessed: feasibility gate failed'} if failed else _report(drv, baseline, source)
    components = {
        "replay": 0.10,
        "method": 0.0 if failed else 0.05 * sum(method[mode]['predictive'] for mode in POLICIES),
        "prediction": 0.15 * _rc_score(mae),
        "energy_saving": 0.25 * (0.55 * mean(es_cost) + 0.25 * mean(es_cool)
                                 + 0.20 * _ratio(es_discomfort, ES_DISCOMFORT_LIMIT)),
        "demand_response": 0.30 * (0.55 * mean(dr_peak) + 0.25 * mean(dr_cost)
                                   + 0.20 * _ratio(dr_discomfort, DR_DISCOMFORT_LIMIT)),
        "report": 0.10 if report['problem'] is None else 0.0,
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
        "prediction_period": "July 26-27",
        "prediction_steps": validation["validation_steps"],
        "cost_fractions": {"energy_saving": round(es_fraction, 6),
                           "demand_response": round(dr_fraction, 6)},
        "narrative_words": report.get('words', 0),
        "report_problem": report['problem'],
        "report_check": report,
        "method_check": method,
        "uncapped_vs_baseline": _comparisons(raw),
        "days": {f"July {day}": {policy: _round(values) for policy, values in raw[day].items()}
                 for day in EVAL_DAYS},
        **stats,
    }
    write(result)


if __name__ == "__main__":
    main()
