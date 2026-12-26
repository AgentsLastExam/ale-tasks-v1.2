"""Score the three results files against the hidden true states of the shipped observations.

assets/truth.npz holds the true states of the simulation behind the agent's input/ files, and
assets/tier1.npz the Tier 1 observations, from which Tier 1's exact Kalman filter is recomputed.
The thresholds are calibrated on these realizations with two independent particle-filter
solvers over many filter seeds (problem_spec.md, Scoring, states them). Bad submissions fail
their own tier; broken references and unexpected verifier errors fail verification.
"""

from __future__ import annotations

import zlib
from pathlib import Path
from zipfile import BadZipFile

import numpy as np
from orbit_verify import write
from method import Fail, array, audit

OUTPUT = Path("/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output")
ASSETS = Path(__file__).resolve().parent / "assets"

T1_MEAN_ERR = 0.05        # time-averaged |pf_mean - kf_mean|
T1_VAR_ERR = 0.15         # time-averaged |pf_var - kf_var| / kf_var
T1_MIN_MEAN_ERR = 0.005
KF_TOL = 1e-6             # agent's Kalman filter against the exact one (atol and rtol)
T2_POS_ERR = 0.60
T2_VEL_ERR = 0.24
T2_MEAN_ESS = 1500.0
T2_NEES = (3.3, 6.0)
T3_FILTER_POS_ERR = 2.5
T3_SMOOTHER_RATIO = 0.92  # smoother position error < 0.92 x filter position error
T3_FILTER_NEES = (1.5, 9.0)
T3_SMOOTHER_NEES = (1.5, 30.0)
T3_MEAN_ESS = 500.0


def number(x: float) -> float | str:
    """JSON-safe value for the report: non-finite numbers become strings."""
    x = float(x)
    return x if np.isfinite(x) else str(x)


def load(name: str, keys: tuple[str, ...]) -> dict[str, np.ndarray]:
    """The named arrays of one results file. Only these are read: extra arrays, which the spec
    says are ignored, never reach memory, however large (a saved particle history is ~0.5 GB)."""
    path = OUTPUT / name
    if not path.is_file():
        raise Fail(f"{name} is missing")
    try:
        with path.open("rb") as stream, np.lib.npyio.NpzFile(stream, allow_pickle=False) as archive:
            if any(info.flag_bits & 1 and info.filename.removesuffix(".npy") in keys
                   for info in archive.zip.infolist()):
                raise Fail(f"{name} has an encrypted required array")
            arrays = {key: archive[key] for key in keys if key in archive.files}
    except (BadZipFile, zlib.error, EOFError, ValueError, TypeError, PermissionError, NotImplementedError) as exc:
        raise Fail(f"{name} is not a readable .npz archive: {exc!r}") from None
    if any(not isinstance(value, np.ndarray) for value in arrays.values()):
        raise Fail(f"{name} has a required entry that is not a NumPy array")
    return arrays


def covariances(arrays: dict[str, np.ndarray], key: str, shape: tuple[int, ...]) -> np.ndarray:
    covs = array(arrays, key, shape)
    if not np.allclose(covs, np.swapaxes(covs, 1, 2), atol=1e-6, rtol=1e-6):
        raise Fail(f"`{key}` is not symmetric")
    symmetric = 0.5 * covs + 0.5 * np.swapaxes(covs, 1, 2)
    if np.min(np.linalg.eigvalsh(symmetric)) < -1e-6:
        raise Fail(f"`{key}` is not positive semidefinite")
    return symmetric


def ess(arrays: dict[str, np.ndarray], steps: int, particles: int) -> np.ndarray:
    values = array(arrays, "ess_trajectory", (steps,))
    if np.any(values < 1.0) or np.any(values > particles + 1e-6):
        raise Fail(f"ess_trajectory leaves [1, {particles}]")
    if np.all(values == values[0]):
        raise Fail("constant ess_trajectory: expected the ESS of each measurement update")
    if np.all(values >= particles / 2) and np.any(np.abs(values - particles) <= 1e-6):
        raise Fail("ess_trajectory shows uniform weights but no triggers; record ESS before resampling")
    return values


def resampling_bounds(values: np.ndarray) -> tuple[int, int]:
    """Tier 2: allow rounding at the trigger and either terminal convention."""
    tolerance = float(np.spacing(np.float32(2500)))
    required = np.count_nonzero(values[:-1] < 2500 - tolerance)
    possible = np.count_nonzero(values <= 2500 + tolerance)
    return int(required), int(possible)


def previous_triggers(values: np.ndarray, threshold: float):
    below = values[:-1] < threshold
    for label, mask in (("below", below), ("at_or_above", ~below)):
        if np.any(mask):
            yield label, mask


def anees(errors: np.ndarray, covs: np.ndarray) -> float:
    """A singular covariance has infinite NEES regardless of the error direction."""
    lam, vec = np.linalg.eigh(covs)
    if np.any(lam <= 0) or np.any(np.linalg.slogdet(covs)[0] <= 0):
        return float("inf")
    proj = np.einsum("tij,ti->tj", vec, errors)
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        return float(np.mean(np.sum(proj * proj / lam, axis=1)))


def kalman_tier1(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Exact filter: the prior N(0, 2) updated with y_0, then predict and update."""
    a, q, r = 0.9, 1.0, 0.5
    means = np.zeros(y.shape[0])
    variances = np.zeros(y.shape[0])
    m, p = 0.0, 2.0
    for t in range(y.shape[0]):
        if t:
            m, p = a * means[t - 1], a * a * variances[t - 1] + q
        k = p / (p + r)
        means[t] = m + k * (y[t] - m)
        variances[t] = (1.0 - k) * p
    return means, variances


def mean_error(est: np.ndarray, truth: np.ndarray) -> float:
    return float(np.mean(np.hypot(est[:, 0] - truth[:, 0], est[:, 1] - truth[:, 1])))


def references() -> dict[str, np.ndarray]:
    with np.load(ASSETS / "truth.npz", allow_pickle=False) as archive:
        truth = {key: archive[key] for key in ("tier1_states", "tier2_states", "tier3_states")}
    with np.load(ASSETS / "tier1.npz", allow_pickle=False) as archive:
        observations = {"observations": archive["observations"]}
    if truth["tier1_states"].shape == (100, 1):
        truth["tier1_states"] = truth["tier1_states"][:, 0]
    try:
        for key, shape in (("tier1_states", (100,)), ("tier2_states", (200, 4)),
                           ("tier3_states", (200, 5))):
            truth[key] = array(truth, key, shape)
        measurements = array(observations, "observations", (100,))
        for tier, shape in enumerate(((100,), (200, 2), (200,)), 1):
            with np.load(OUTPUT.parent / 'input' / f'tier{tier}.npz', allow_pickle=False) as archive:
                truth[f'tier{tier}_obs'] = array(archive, 'observations', shape)
                if tier == 3 and not np.array_equal(array(archive, 'sensor_index', (200,)),
                                                   1 + np.arange(200) % 2):
                    raise ValueError('Invalid verifier sensor schedule')
        if not np.array_equal(measurements, truth['tier1_obs']):
            raise ValueError('Mismatched verifier Tier 1 observations')
    except Fail as exc:
        raise ValueError(f"Invalid verifier data: {exc}") from exc
    with np.errstate(over="raise", invalid="raise"):
        truth["kf_means"], truth["kf_vars"] = kalman_tier1(measurements)
    return truth


def tier1(truth: dict[str, np.ndarray]) -> tuple[bool, dict]:
    arrays = load("tier1_results.npz", ("kf_means", "kf_vars", "pf_means", "pf_vars", "ess_trajectory"))
    n = len(truth["kf_means"])
    kf_means = array(arrays, "kf_means", (n,))
    kf_vars = array(arrays, "kf_vars", (n,))
    pf_means = array(arrays, "pf_means", (n,))
    pf_vars = array(arrays, "pf_vars", (n,))
    ess_values = ess(arrays, n, 1000)
    if np.any(pf_vars < 0):
        raise Fail("pf_vars has negative values")
    exact_means, exact_vars = truth["kf_means"], truth["kf_vars"]
    kf_ok = bool(np.allclose(kf_means, exact_means, atol=KF_TOL, rtol=KF_TOL)
                 and np.allclose(kf_vars, exact_vars, atol=KF_TOL, rtol=KF_TOL))
    discrepancies = pf_means - exact_means
    mean_err = float(np.mean(np.abs(discrepancies)))
    var_err = float(np.mean(np.abs(pf_vars - exact_vars) / exact_vars))
    shifted_kf = np.allclose(pf_means, exact_means + np.median(discrepancies), atol=KF_TOL, rtol=KF_TOL)
    copied_vars = np.allclose(pf_vars, exact_vars, atol=KF_TOL, rtol=KF_TOL)
    metrics = {
        "kf_max_abs_diff_means": number(np.max(np.abs(kf_means - exact_means))),
        "kf_max_abs_diff_vars": number(np.max(np.abs(kf_vars - exact_vars))),
        "kf_matches_exact": kf_ok,
        "pf_means_match_shifted_kf": bool(shifted_kf),
        "pf_vars_match_exact_kf": bool(copied_vars),
        "time_avg_abs_error_mean": number(mean_err),
        "time_avg_rel_error_var": number(var_err),
        "mean_ess": number(np.mean(ess_values)),
    }
    for label, mask in previous_triggers(ess_values, 500):
        metrics[f"mean_error_after_ess_{label}_half"] = number(np.mean(np.abs(discrepancies[1:][mask])))
    passed = (kf_ok and not shifted_kf and not copied_vars
              and T1_MIN_MEAN_ERR <= mean_err < T1_MEAN_ERR and var_err < T1_VAR_ERR)
    return passed, metrics


def tier2(truth: dict[str, np.ndarray]) -> tuple[bool, dict]:
    arrays = load("tier2_results.npz", ("filter_means", "filter_covs", "ess_trajectory",
                                         "num_resampling_events"))
    states = truth["tier2_states"]
    n = states.shape[0]
    means = array(arrays, "filter_means", (n, 4))
    covs = covariances(arrays, "filter_covs", (n, 4, 4))
    ess_values = ess(arrays, n, 5000)
    if "num_resampling_events" not in arrays:
        raise Fail("missing array `num_resampling_events`")
    events = arrays["num_resampling_events"]
    if events.dtype.kind not in "fiu" or events.size != 1:
        raise Fail("num_resampling_events is not a numeric scalar")
    events = float(events.reshape(()))
    if not (np.isfinite(events) and events == round(events) and 0 <= events <= n):
        raise Fail(f"num_resampling_events {events} is not an integer from 0 to {n}")
    minimum, maximum = resampling_bounds(ess_values)
    count_matches = minimum <= events <= maximum
    pos = mean_error(means, states)
    vel = mean_error(means[:, 2:], states[:, 2:])
    mean_ess = float(np.mean(ess_values))
    nees = anees(states - means, covs)
    metrics = {
        "time_avg_position_error": number(pos),
        "time_avg_velocity_error": number(vel),
        "mean_ess": number(mean_ess),
        "time_avg_nees": number(nees),
        "num_resampling_events": int(events),
        "minimum_events_from_ess": minimum,
        "maximum_events_from_ess": maximum,
        "event_count_matches_ess": count_matches,
    }
    for label, mask in previous_triggers(ess_values, 2500):
        metrics[f"position_error_after_ess_{label}_half"] = number(mean_error(means[1:][mask], states[1:][mask]))
    passed = (count_matches and pos < T2_POS_ERR and vel < T2_VEL_ERR
              and mean_ess > T2_MEAN_ESS and T2_NEES[0] < nees < T2_NEES[1])
    return passed, metrics


def tier3(truth: dict[str, np.ndarray]) -> tuple[bool, dict]:
    arrays = load("tier3_results.npz", ("filter_means", "filter_covs", "smoother_means", "smoother_covs",
                                         "ess_trajectory"))
    states = truth["tier3_states"]
    n = states.shape[0]
    f_means = array(arrays, "filter_means", (n, 5))
    f_covs = covariances(arrays, "filter_covs", (n, 5, 5))
    s_means = array(arrays, "smoother_means", (n, 5))
    s_covs = covariances(arrays, "smoother_covs", (n, 5, 5))
    ess_values = ess(arrays, n, 50000)
    f_pos = mean_error(f_means, states)
    s_pos = mean_error(s_means, states)
    f_nees = anees(states - f_means, f_covs)
    s_nees = anees(states - s_means, s_covs)
    mean_ess = float(np.mean(ess_values))
    copied_covs = np.array_equal(f_covs, s_covs)
    terminal_distance = anees(s_means[-1:] - f_means[-1:], f_covs[-1:])
    metrics = {
        "time_avg_filter_position_error": number(f_pos),
        "time_avg_smoother_position_error": number(s_pos),
        "smoother_to_filter_error_ratio": number(s_pos / f_pos) if f_pos > 0 else "inf",
        "smoother_position_error_reduction": number(f_pos - s_pos),
        "smoother_position_margin": number(T3_SMOOTHER_RATIO * f_pos - s_pos),
        "smoother_covs_equal_filter_covs": copied_covs,
        "terminal_mean_mahalanobis_distance": number(np.sqrt(terminal_distance)),
        "time_avg_filter_nees": number(f_nees),
        "time_avg_smoother_nees": number(s_nees),
        "mean_ess": number(mean_ess),
    }
    passed = (not copied_covs and f_pos < T3_FILTER_POS_ERR and s_pos < T3_SMOOTHER_RATIO * f_pos
              and T3_FILTER_NEES[0] < f_nees < T3_FILTER_NEES[1]
              and T3_SMOOTHER_NEES[0] < s_nees < T3_SMOOTHER_NEES[1] and mean_ess > T3_MEAN_ESS)
    return passed, metrics


def check_method(tier, observations):
    if not any(path.is_file() and path.stat().st_size for path in OUTPUT.rglob('*.py')):
        raise Fail('missing Python solver source')
    return audit(tier, observations, load)


def judge(tier, scorer, truth: dict[str, np.ndarray]) -> dict:
    result = {'passed': False, 'score': 0, 'numerical_score': 0}
    try:
        passed, metrics = scorer(truth)
        result.update(numerical_score=int(passed), metrics=metrics)
        result['method'] = check_method(tier, truth[f'tier{tier}_obs'])
    except Fail as exc:
        return result | {'reason': str(exc)}
    return result | {'passed': bool(passed), 'score': int(passed),
                     'reason': 'checks passed' if passed else 'numerical checks failed'}


def aggregate(report, key):
    if not report['tier1'][key] or not report['tier2'][key]:
        return 0.0
    return 1.0 if report['tier3'][key] else 0.5


def main() -> None:
    truth = references()
    report = {f'tier{tier}': judge(tier, scorer, truth)
              for tier, scorer in enumerate((tier1, tier2, tier3), 1)}
    write({'reward': aggregate(report, 'score'), 'numerical_reward': aggregate(report, 'numerical_score'),
           **report})


if __name__ == "__main__":
    main()
