"""Score the three results files against the hidden true states of the shipped observations.

assets/truth.npz holds the true states of the simulation behind the agent's input/ files, and
assets/tier1.npz the Tier 1 observations, from which Tier 1's exact Kalman filter is recomputed.
The thresholds are calibrated on these realizations with two independent particle-filter
solvers over many filter seeds (problem_spec.md, Scoring, states them). A missing, unreadable or
malformed file fails its tier; nothing the agent wrote can stop the score being written.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from orbit_verify import write

OUTPUT = Path("/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output")
ASSETS = Path(__file__).resolve().parent / "assets"

T1_MEAN_ERR = 0.05        # time-averaged |pf_mean - kf_mean|
T1_VAR_ERR = 0.15         # time-averaged |pf_var - kf_var| / kf_var
# A 1000-particle filter always carries Monte Carlo error: 21,000 honest runs gave a time-averaged
# mean error of at least 0.015. Below 0.005 the "particle filter" is the Kalman filter copied.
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


class Fail(Exception):
    """A deliverable that fails its tier's format checks."""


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
        with np.load(path, allow_pickle=False) as archive:
            return {key: archive[key] for key in keys if key in archive.files}
    except Exception as exc:  # not an .npz archive, pickled objects, corrupt zip
        raise Fail(f"{name} is not a readable .npz archive: {exc!r}") from None


def array(arrays: dict[str, np.ndarray], key: str, shape: tuple[int, ...]) -> np.ndarray:
    if key not in arrays:
        raise Fail(f"missing array `{key}`")
    value = arrays[key]
    if value.dtype.kind not in "fiu":
        raise Fail(f"`{key}` has non-numeric dtype {value.dtype}")
    if value.shape != shape:
        raise Fail(f"`{key}` has shape {value.shape}, expected {shape}")
    value = value.astype(float)
    if not np.all(np.isfinite(value)):
        raise Fail(f"`{key}` contains non-finite values")
    return value


def covariances(arrays: dict[str, np.ndarray], key: str, shape: tuple[int, ...]) -> np.ndarray:
    covs = array(arrays, key, shape)
    if not np.allclose(covs, np.swapaxes(covs, 1, 2), atol=1e-6, rtol=1e-6):
        raise Fail(f"`{key}` is not symmetric")
    if np.min(np.linalg.eigvalsh(0.5 * (covs + np.swapaxes(covs, 1, 2)))) < -1e-6:
        raise Fail(f"`{key}` is not positive semidefinite")
    return covs


def ess(arrays: dict[str, np.ndarray], steps: int, particles: int) -> np.ndarray:
    values = array(arrays, "ess_trajectory", (steps,))
    if np.any(values < 1.0) or np.any(values > particles + 1e-6):
        raise Fail(f"ess_trajectory leaves [1, {particles}]")
    return values


def anees(errors: np.ndarray, covs: np.ndarray) -> float:
    """Time-averaged NEES; a covariance with an eigenvalue <= 0 makes that step's NEES ~inf."""
    lam, vec = np.linalg.eigh(0.5 * (covs + np.swapaxes(covs, 1, 2)))
    lam = np.where(lam > 0, lam, 1e-300)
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


def tier1(truth: dict[str, np.ndarray]) -> tuple[bool, dict]:
    arrays = load("tier1_results.npz", ("kf_means", "kf_vars", "pf_means", "pf_vars", "ess_trajectory"))
    n = truth["tier1_states"].shape[0]
    kf_means = array(arrays, "kf_means", (n,))
    kf_vars = array(arrays, "kf_vars", (n,))
    pf_means = array(arrays, "pf_means", (n,))
    pf_vars = array(arrays, "pf_vars", (n,))
    ess_values = ess(arrays, n, 1000)
    if np.any(pf_vars < 0):
        raise Fail("pf_vars has negative values")
    exact_means, exact_vars = kalman_tier1(np.load(ASSETS / "tier1.npz")["observations"].astype(float))
    kf_ok = bool(np.allclose(kf_means, exact_means, atol=KF_TOL, rtol=KF_TOL)
                 and np.allclose(kf_vars, exact_vars, atol=KF_TOL, rtol=KF_TOL))
    mean_err = float(np.mean(np.abs(pf_means - exact_means)))
    var_err = float(np.mean(np.abs(pf_vars - exact_vars) / exact_vars))
    metrics = {
        "kf_max_abs_diff_means": number(np.max(np.abs(kf_means - exact_means))),
        "kf_max_abs_diff_vars": number(np.max(np.abs(kf_vars - exact_vars))),
        "kf_matches_exact": kf_ok,
        "time_avg_abs_error_mean": number(mean_err),
        "time_avg_rel_error_var": number(var_err),
        "mean_ess": number(np.mean(ess_values)),
    }
    return kf_ok and T1_MIN_MEAN_ERR <= mean_err < T1_MEAN_ERR and var_err < T1_VAR_ERR, metrics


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
    }
    passed = pos < T2_POS_ERR and vel < T2_VEL_ERR and mean_ess > T2_MEAN_ESS and T2_NEES[0] < nees < T2_NEES[1]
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
    metrics = {
        "time_avg_filter_position_error": number(f_pos),
        "time_avg_smoother_position_error": number(s_pos),
        "smoother_to_filter_error_ratio": number(s_pos / f_pos) if f_pos > 0 else "inf",
        "time_avg_filter_nees": number(f_nees),
        "time_avg_smoother_nees": number(s_nees),
        "mean_ess": number(mean_ess),
    }
    passed = (f_pos < T3_FILTER_POS_ERR and s_pos < T3_SMOOTHER_RATIO * f_pos
              and T3_FILTER_NEES[0] < f_nees < T3_FILTER_NEES[1]
              and T3_SMOOTHER_NEES[0] < s_nees < T3_SMOOTHER_NEES[1] and mean_ess > T3_MEAN_ESS)
    return passed, metrics


def judge(scorer, truth: dict[str, np.ndarray]) -> dict:
    try:
        passed, metrics = scorer(truth)
    except Fail as exc:
        return {"passed": False, "reason": str(exc)}
    except Exception as exc:  # any other failure on the agent's arrays fails the tier
        return {"passed": False, "reason": f"unusable arrays: {exc!r}"}
    return {"passed": bool(passed), "reason": "thresholds met" if passed else "thresholds not met",
            "metrics": metrics}


def main() -> None:
    with np.load(ASSETS / "truth.npz") as archive:
        truth = {key: archive[key] for key in archive.files}
    report = {name: judge(scorer, truth) for name, scorer in
              (("tier1", tier1), ("tier2", tier2), ("tier3", tier3))}
    reward = 0.0
    if report["tier1"]["passed"] and report["tier2"]["passed"]:
        reward = 1.0 if report["tier3"]["passed"] else 0.5
    write({"reward": reward, **report})


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # a verifier bug must still score, not crash
        write({"reward": 0.0, "error": repr(exc)})
        sys.exit(0)
