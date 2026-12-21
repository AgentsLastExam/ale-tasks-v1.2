"""Scoring logic for business_finance/american_option_pricing_ls.

v1.1's scripts/score_american_option_outputs.py at 2e91edd, with these changes, each tested
against valid alternatives and against shortcuts (pipeline record for this Task):

- The Tier 2 exercise boundary is compared with the reference (mean absolute difference at most
  1.0, under either index convention, with 0 and NaN both meaning no exercise). v1.1 checked its
  shape only, so plausible numbers written without any simulation scored full marks.
- Tier 3: the price tolerance is 0.10 (v1.1 0.30 admitted the European price) and every Greek
  must be within 10% of the reference (v1.1's factor-of-3 band admitted guesses).
- The Tier 2 standard error must be positive.
- The Tier 2 early-exercise premium may be measured against the same-path European Monte Carlo
  price or the Black-Scholes price; the specification does not say which.
- Consistency identities allow 1e-3 (relative for the weighted delta sum, whose rounding error is
  multiplied by S0) and the boundary sample 0.006, so outputs rounded to four or five decimals or the
  sample to cents pass; "tier3": null scores as a missing Tier 3 instead of failing everything.
- Compare each tier jointly to the seeded estimates for one draw order, including the
  entire exercise profile in Tier 2 and each fixed-stop sensitivity in Tier 3.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

REQUIRED_OUTPUT_FILES = ("results.json", "exercise_boundary_tier2.npy")
REQUIRED_REFERENCE_FILES = ("results.json", "exercise_boundary_tier2.npy")

TIER1_TOLERANCES = {
    "bs_price": 1e-4,
    "bs_delta": 1e-4,
    "bs_gamma": 1e-4,
    "bs_vega": 1e-2,
    "bs_theta": 1e-4,
}
TIER2_PRICE_TOLERANCE = 0.20
TIER3_PRICE_TOLERANCE = 0.10
GREEK_REL_TOL = 0.10
FROZEN_GREEK_REL_TOL = 0.001
BOUNDARY_MIN = 70.0
BOUNDARY_MAX = 115.0
BOUNDARY_MAE_LIMIT = 1.0
BOUNDARY_MIN_COMMON = 80
IDENTITY_TOL = 1e-3
ROUNDING_TOL = 5.1e-5
SEEDED_BOUNDARY_MAE = 0.02
SEEDED_BOUNDARY_MAX = 0.10
SEED = 77777
SCALARS = {
    "tier2": ("european_mc_from_paths", "american_put_price", "american_put_se"),
    "tier3": ("european_basket_put_mc", "american_basket_put_price", "american_basket_put_se"),
}


@dataclass
class TierReport:
    passed: bool
    reason: str
    metrics: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "reason": self.reason,
            "metrics": self.metrics,
            "notes": self.notes,
        }


@dataclass
class ScoreReport:
    score: float
    results_json_present: bool
    boundary_present: bool
    results_json_valid: bool
    tier1: TierReport
    tier2: TierReport
    tier3: TierReport
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "results_json_present": self.results_json_present,
            "boundary_present": self.boundary_present,
            "results_json_valid": self.results_json_valid,
            "tier1": self.tier1.to_dict(),
            "tier2": self.tier2.to_dict(),
            "tier3": self.tier3.to_dict(),
            "notes": self.notes,
        }


def _load_json(blob: bytes) -> dict[str, Any]:
    data = json.loads(blob.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("results.json must contain a JSON object")
    return data


def _load_npy(blob: bytes) -> np.ndarray:
    if not blob.startswith(b"\x93NUMPY"):
        raise ValueError("expected a NumPy .npy array")
    with io.BytesIO(blob) as handle:
        array = np.load(handle, allow_pickle=False)
    if array.shape != (100,) or array.dtype.kind not in "fi":
        raise ValueError("expected a numeric boundary array of shape (100,)")
    return array.astype(float)


def _ok(reason: str, **metrics: Any) -> TierReport:
    return TierReport(True, reason, metrics=metrics)


def _fail(reason: str, **metrics: Any) -> TierReport:
    return TierReport(False, reason, metrics=metrics)


def _float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{label} must be finite") from exc
    if not np.isfinite(value):
        raise ValueError(f"{label} must be finite")
    return value


def _bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be a boolean")
    return value


def _float_list(value: Any, label: str, expected_len: int) -> list[float]:
    if not isinstance(value, list) or len(value) != expected_len:
        raise ValueError(f"{label} must be a list of length {expected_len}")
    return [_float(item, f"{label}[{idx}]") for idx, item in enumerate(value)]


def _validate_constants(section: dict[str, Any], expected: dict[str, Any], prefix: str) -> None:
    if not isinstance(section, dict):
        raise ValueError(f"{prefix} must be an object")
    for key, expected_value in expected.items():
        if key not in section:
            raise ValueError(f"missing {prefix}.{key}")
        actual = section[key]
        if isinstance(expected_value, float):
            if abs(_float(actual, f"{prefix}.{key}") - expected_value) > 1e-9:
                raise ValueError(f"{prefix}.{key} must equal {expected_value}")
        else:
            if actual != expected_value:
                raise ValueError(f"{prefix}.{key} must equal {expected_value}")


def _validate_tier1(results: dict[str, Any], reference: dict[str, Any]) -> TierReport:
    try:
        tier = results["tier1"]
        ref = reference["tier1"]
    except KeyError as exc:
        return _fail(f"missing {exc.args[0]} in tier1")

    try:
        _validate_constants(
            tier,
            {"S0": 100.0, "K": 100.0, "r": 0.05, "sigma": 0.2, "T": 1.0, "mc_n_paths": 100000},
            "tier1",
        )
        metric_errors: dict[str, float] = {}
        for key, tol in TIER1_TOLERANCES.items():
            actual = _float(tier[key], f"tier1.{key}")
            target = _float(ref[key], f"reference.tier1.{key}")
            error = abs(actual - target)
            metric_errors[f"{key}_abs_error"] = error
            if error > tol:
                return _fail(f"tier1 {key} differs from reference by {error:.6g} > {tol}", **metric_errors)

        mc_price = _float(tier["mc_price"], "tier1.mc_price")
        mc_stderr = _float(tier["mc_stderr"], "tier1.mc_stderr")
        if mc_stderr <= 0:
            return _fail("tier1.mc_stderr must be positive")
        if not _bool(tier["mc_within_2se"], "tier1.mc_within_2se"):
            return _fail("tier1.mc_within_2se must be true")

        bs_price = _float(tier["bs_price"], "tier1.bs_price")
        mc_gap = abs(mc_price - bs_price)
        if mc_gap > 2.0 * mc_stderr + 1e-12:
            return _fail("tier1.mc_price is not within 2 standard errors of tier1.bs_price", mc_gap=mc_gap)

        return _ok("tier1 checks passed", mc_gap=mc_gap, **metric_errors)
    except (KeyError, ValueError) as exc:
        return _fail(str(exc))


def boundary_mae_best(boundary: np.ndarray, reference_boundary: np.ndarray):
    """|x| <= 1e-12 is NaN in both arrays; MAE over mutually finite entries for
    (a) sub[t] vs ref[t], (b) sub[i] vs ref[i+1] (dates 1-100), (c) sub[i+1] vs ref[i];
    minimum over alignments with >= BOUNDARY_MIN_COMMON common entries. None if none qualifies."""
    sub = np.asarray(boundary, dtype=float).copy()
    ref = np.asarray(reference_boundary, dtype=float).copy()
    sub[np.abs(sub) <= 1e-12] = np.nan
    ref[np.abs(ref) <= 1e-12] = np.nan
    alignments = {
        "same_index": (sub, ref),
        "sub_i_vs_ref_i+1": (sub[:-1], ref[1:]),
        "sub_i+1_vs_ref_i": (sub[1:], ref[:-1]),
    }
    best = None
    for name, (a, b) in alignments.items():
        mask = np.isfinite(a) & np.isfinite(b)
        count = int(mask.sum())
        if count < BOUNDARY_MIN_COMMON:
            continue
        mae = float(np.mean(np.abs(a[mask] - b[mask])))
        if best is None or mae < best[1]:
            best = (name, mae, count)
    return best


def _validate_boundary(boundary: np.ndarray, tier2: dict[str, Any], reference_boundary: np.ndarray) -> TierReport:
    if boundary.shape != (100,):
        return _fail(f"exercise_boundary_tier2.npy has shape {boundary.shape}, expected (100,)")
    if boundary.dtype.kind not in {"f", "i"}:
        return _fail("exercise_boundary_tier2.npy must be numeric")
    if np.isinf(boundary).any():
        return _fail("use NaN, not infinity, when no paths exercise")

    finite_mask = np.isfinite(boundary)
    finite_values = boundary[finite_mask]
    if finite_values.size < 80:
        return _fail("exercise boundary must contain at least 80 finite entries")

    non_zero_finite = finite_values[np.abs(finite_values) > 1e-12]
    if non_zero_finite.size < 80:
        return _fail("exercise boundary must contain at least 80 non-zero finite entries")
    if np.min(non_zero_finite) < BOUNDARY_MIN or np.max(non_zero_finite) > BOUNDARY_MAX:
        return _fail(
            "exercise boundary non-zero finite entries must stay inside the published range",
            boundary_min=float(np.min(non_zero_finite)),
            boundary_max=float(np.max(non_zero_finite)),
        )

    sampled = boundary[::10]
    sampled_finite = sampled[np.isfinite(sampled)]
    sampled_non_zero = sampled_finite[np.abs(sampled_finite) > 1e-12]
    if sampled_non_zero.size < 7:
        return _fail("exercise boundary sampled points must contain at least 7 non-zero finite entries")

    monotonic_violations = int(np.sum(np.diff(sampled_non_zero) < -1e-6))
    if monotonic_violations > 2:
        return _fail("exercise boundary sample is too non-monotone", monotonic_violations=monotonic_violations)

    if not finite_mask[-10:].any():
        return _fail("exercise boundary tail missing")
    last_ten_median = float(np.nanmedian(boundary[-10:]))
    if last_ten_median <= 95.0:
        return _fail("exercise boundary tail median must exceed 95", last_ten_median=last_ten_median)

    sample_json = tier2.get("exercise_boundary_sample")
    if not isinstance(sample_json, list) or len(sample_json) != 10:
        return _fail("tier2.exercise_boundary_sample must be a list of length 10")
    for idx, (json_value, npy_value) in enumerate(zip(sample_json, sampled)):
        if json_value is None:
            if np.isfinite(npy_value):
                return _fail(f"tier2.exercise_boundary_sample[{idx}] is null but boundary sample is finite")
            continue
        try:
            parsed = _float(json_value, f"tier2.exercise_boundary_sample[{idx}]")
        except ValueError as exc:
            return _fail(str(exc))
        if not np.isfinite(npy_value) or abs(parsed - float(npy_value)) > 0.006:
            return _fail(f"tier2.exercise_boundary_sample[{idx}] does not match exercise_boundary_tier2.npy")
    best = boundary_mae_best(boundary, reference_boundary)
    if best is None:
        return _fail("exercise boundary shares fewer than 80 finite entries with the reference under every alignment")
    alignment, mae, common = best
    if mae > BOUNDARY_MAE_LIMIT:
        return _fail("exercise boundary differs from the reference boundary",
                     boundary_mae=mae, boundary_alignment=alignment, boundary_common=common)

    return _ok(
        "tier2 boundary checks passed",
        monotonic_violations=monotonic_violations,
        last_ten_median=last_ten_median,
        finite_entries=int(finite_values.size),
        non_zero_entries=int(non_zero_finite.size),
        boundary_mae=mae,
        boundary_alignment=alignment,
        boundary_common=common,
    )


def _validate_tier2(results: dict[str, Any], reference: dict[str, Any], boundary: np.ndarray,
                    reference_boundary: np.ndarray) -> TierReport:
    try:
        tier = results["tier2"]
        ref = reference["tier2"]
    except KeyError as exc:
        return _fail(f"missing {exc.args[0]} in tier2")

    try:
        _validate_constants(
            tier,
            {
                "S0": 100.0,
                "K": 110.0,
                "r": 0.05,
                "sigma": 0.2,
                "T": 1.0,
                "n_paths": 100000,
                "n_steps": 100,
                "poly_degree": 3,
            },
            "tier2",
        )
        bs_european_put = _float(tier["bs_european_put"], "tier2.bs_european_put")
        bs_error = abs(bs_european_put - _float(ref["bs_european_put"], "reference.tier2.bs_european_put"))
        if bs_error > 1e-4:
            return _fail("tier2.bs_european_put does not match the Black-Scholes reference", bs_error=bs_error)

        american_put_price = _float(tier["american_put_price"], "tier2.american_put_price")
        american_price_error = abs(american_put_price - _float(ref["american_put_price"], "reference.tier2.american_put_price"))
        if american_price_error > TIER2_PRICE_TOLERANCE:
            return _fail(
                "tier2.american_put_price is outside the allowed tolerance",
                american_price_error=american_price_error,
            )

        american_put_se = _float(tier["american_put_se"], "tier2.american_put_se")
        if american_put_se <= 0.0 or american_put_se >= 0.05:
            return _fail("tier2.american_put_se must be in (0, 0.05)", american_put_se=american_put_se)

        european_mc_from_paths = _float(tier["european_mc_from_paths"], "tier2.european_mc_from_paths")
        early_exercise_premium = _float(tier["early_exercise_premium"], "tier2.early_exercise_premium")
        premium_consistency = min(
            abs((american_put_price - european_mc_from_paths) - early_exercise_premium),
            abs((american_put_price - bs_european_put) - early_exercise_premium),
        )
        if premium_consistency > IDENTITY_TOL:
            return _fail("tier2.early_exercise_premium is inconsistent with tier2 prices", premium_consistency=premium_consistency)
        if early_exercise_premium <= 0.5:
            return _fail("tier2.early_exercise_premium must exceed 0.5", early_exercise_premium=early_exercise_premium)

        if not _bool(tier["premium_positive"], "tier2.premium_positive"):
            return _fail("tier2.premium_positive must be true")
        if not _bool(tier["bs_underestimates"], "tier2.bs_underestimates"):
            return _fail("tier2.bs_underestimates must be true")

        boundary_report = _validate_boundary(boundary, tier, reference_boundary)
        if not boundary_report.passed:
            return boundary_report

        return _ok(
            "tier2 checks passed",
            american_price_error=american_price_error,
            bs_error=bs_error,
            early_exercise_premium=early_exercise_premium,
            american_put_se=american_put_se,
            **boundary_report.metrics,
        )
    except (KeyError, ValueError) as exc:
        return _fail(str(exc))


def _validate_tier3(results: dict[str, Any], reference: dict[str, Any]) -> TierReport:
    if "tier3" not in results or not isinstance(results["tier3"], dict):
        return _fail("missing tier3")
    try:
        tier = results["tier3"]
        ref = reference["tier3"]
        _validate_constants(
            tier,
            {
                "n_assets": 5,
                "S0": [100.0, 100.0, 100.0, 100.0, 100.0],
                "sigma": [0.18, 0.22, 0.25, 0.20, 0.28],
                "weights": [0.25, 0.20, 0.20, 0.15, 0.20],
                "K": 95.0,
                "r": 0.05,
                "T": 1.0,
                "rho": 0.3,
                "n_paths": 200000,
                "n_steps": 100,
                "poly_degree": 3,
            },
            "tier3",
        )
        american_price = _float(tier["american_basket_put_price"], "tier3.american_basket_put_price")
        ref_american_price = _float(ref["american_basket_put_price"], "reference.tier3.american_basket_put_price")
        american_price_error = abs(american_price - ref_american_price)
        if american_price_error > TIER3_PRICE_TOLERANCE:
            return _fail(
                "tier3.american_basket_put_price is outside the allowed tolerance",
                american_price_error=american_price_error,
            )

        american_se = _float(tier["american_basket_put_se"], "tier3.american_basket_put_se")
        if american_se <= 0.0 or american_se >= 0.05:
            return _fail("tier3.american_basket_put_se must be in (0, 0.05)", american_basket_put_se=american_se)

        european_mc = _float(tier["european_basket_put_mc"], "tier3.european_basket_put_mc")
        early_exercise_premium = _float(tier["early_exercise_premium"], "tier3.early_exercise_premium")
        premium_consistency = abs((american_price - european_mc) - early_exercise_premium)
        if premium_consistency > IDENTITY_TOL:
            return _fail("tier3.early_exercise_premium is inconsistent with basket prices", premium_consistency=premium_consistency)
        if early_exercise_premium <= 0.0:
            return _fail("tier3.early_exercise_premium must be positive", early_exercise_premium=early_exercise_premium)

        deltas = _float_list(tier["deltas"], "tier3.deltas", 5)
        vegas = _float_list(tier["vegas"], "tier3.vegas", 5)
        if not all(delta < 0.0 for delta in deltas):
            return _fail("tier3 deltas must all be negative")
        if not all(vega > 0.0 for vega in vegas):
            return _fail("tier3 vegas must all be positive")

        ref_deltas = _float_list(ref["deltas"], "reference.tier3.deltas", 5)
        ref_vegas = _float_list(ref["vegas"], "reference.tier3.vegas", 5)
        for label, actuals, targets in (("delta", deltas, ref_deltas), ("vega", vegas, ref_vegas)):
            for idx, (actual, target) in enumerate(zip(actuals, targets)):
                rel = abs(actual / target - 1.0)
                if rel > GREEK_REL_TOL:
                    return _fail(f"tier3 {label}[{idx}] relative error {rel:.4f} exceeds {GREEK_REL_TOL}", rel_error=rel)

        weights = _float_list(tier["weights"], "tier3.weights", 5)
        s0 = _float_list(tier["S0"], "tier3.S0", 5)
        implied_weighted_delta_sum = float(sum(w * s * d for w, s, d in zip(weights, s0, deltas)))
        weighted_delta_sum = _float(tier["weighted_delta_sum"], "tier3.weighted_delta_sum")
        if abs(implied_weighted_delta_sum - weighted_delta_sum) > IDENTITY_TOL * max(1.0, abs(weighted_delta_sum)):
            return _fail(
                "tier3.weighted_delta_sum is inconsistent with weights, S0, and deltas",
                weighted_delta_sum_error=abs(implied_weighted_delta_sum - weighted_delta_sum),
            )

        return _ok(
            "tier3 checks passed",
            american_price_error=american_price_error,
            american_basket_put_se=american_se,
            early_exercise_premium=early_exercise_premium,
        )
    except (KeyError, ValueError) as exc:
        return _fail(str(exc))


@cache
def _validation_stats(order: str, paired: bool) -> tuple[float, float, int]:
    count = 50000 if paired else 100000
    rng = np.random.default_rng(SEED)
    if order == "terminal":
        normal = rng.standard_normal(count)
    elif order == "step_major":
        normal = sum(rng.standard_normal(count) for _ in range(100)) / 10
    else:
        normal = np.concatenate([
            rng.standard_normal((1000, 100)).sum(axis=1) for _ in range(count // 1000)
        ]) / 10

    def discounted(shock):
        return np.exp(-0.05) * np.maximum(100 - 100 * np.exp(0.03 + 0.2 * shock), 0)

    values = discounted(normal)
    if paired:
        values = (values + discounted(-normal)) / 2
    return float(values.mean()), float(values.std() / np.sqrt(count)), count


def _se_error(actual: float, population_se: float, count: int) -> float:
    sample_se = population_se * (count / (count - 1)) ** 0.5
    return min(abs(actual - population_se), abs(actual - sample_se))


def _check_validation(tier, bs_price, report):
    for order in ("terminal", "path_major", "step_major"):
        for paired in (False, True):
            mean, stderr, count = _validation_stats(order, paired)
            mean_error = abs(tier["mc_price"] - mean)
            se_error = _se_error(tier["mc_stderr"], stderr, count)
            if mean_error <= ROUNDING_TOL and se_error <= ROUNDING_TOL:
                report.metrics.update(draw_order=order, independent_observations=count,
                                      mc_mean_error=mean_error, mc_se_error=se_error,
                                      validation_z=abs(mean - bs_price) / stderr)
                if abs(mean - bs_price) > 2 * stderr:
                    return _fail("seeded validation exceeds two standard errors", **report.metrics)
                return report
    return _fail("tier1 MC mean and SE do not match any seeded validation estimator", **report.metrics)


def _check_seeded_boundary(boundary, target, report):
    boundary = np.where(boundary == 0, np.nan, boundary)
    if np.array_equal(np.isnan(boundary), np.isnan(target)):
        dates, exercise = "0-99", boundary[1:]
    elif np.array_equal(np.isnan(boundary[:-1]), np.isnan(target[1:])):
        if not np.isnan(boundary[-1]) and abs(boundary[-1] - 110) > SEEDED_BOUNDARY_MAX:
            return _fail("inconsistent maturity boundary", **report.metrics)
        dates, exercise = "1-100", boundary[:-1]
    else:
        return _fail("no-exercise dates do not match the seeded LS profile", **report.metrics)
    errors = np.abs(exercise - target[1:])
    mean, maximum = float(np.nanmean(errors)), float(np.nanmax(errors))
    report.metrics.update(boundary_dates=dates, seeded_boundary_mae=mean,
                          seeded_boundary_max_error=maximum)
    if mean > SEEDED_BOUNDARY_MAE or maximum > SEEDED_BOUNDARY_MAX:
        return _fail("exercise profile does not match the seeded LS estimates", **report.metrics)
    return report


def _check_estimates(label, tier, profiles, report, boundary=None):
    european, american, stderr = SCALARS[label]
    order = min(profiles, key=lambda key: abs(tier[european] - profiles[key][0][label][european]))
    target, target_boundary = profiles[order]
    target = target[label]
    errors = {
        european: abs(tier[european] - target[european]),
        american: abs(tier[american] - target[american]),
        stderr: _se_error(tier[stderr], target[stderr], target["n_paths"]),
    }
    report.metrics.update(nearest_draw_order=order, seeded_errors=errors)
    for key, error in errors.items():
        if error > ROUNDING_TOL:
            return _fail(f"{label}.{key} does not match the same seeded paths", **report.metrics)
    if label == "tier2":
        return _check_seeded_boundary(boundary, target_boundary, report)
    worst_error = 0.0
    worst_component = None
    for greek in ("deltas", "vegas"):
        differences = np.abs(np.asarray(tier[greek]) - target[greek])
        relative = differences / np.abs(target[greek])
        index = int(relative.argmax())
        maximum = float(relative[index])
        report.metrics[f"{greek}_frozen_max_abs_error"] = float(differences.max())
        report.metrics[f"{greek}_frozen_max_relative_error"] = maximum
        if maximum > worst_error:
            worst_component, worst_error = f"{greek}[{index}]", maximum
    if worst_error > FROZEN_GREEK_REL_TOL + 1e-14:
        return _fail(f"tier3.{worst_component} differs from the same-path fixed-stop estimate "
                     f"by {worst_error:.4%} (limit {FROZEN_GREEK_REL_TOL:.1%})", **report.metrics)
    return report


def _profiles(reference_payloads):
    missing = set(REQUIRED_REFERENCE_FILES) - reference_payloads.keys()
    if missing:
        raise ValueError(f"missing reference files: {sorted(missing)}")
    reference = _load_json(reference_payloads["results.json"])
    boundary = _load_npy(reference_payloads["exercise_boundary_tier2.npy"])
    boundary[boundary == 0] = np.nan
    step = _load_json(Path(__file__).with_name("step_major.json").read_bytes())
    profiles = {"path_major": (reference, boundary),
                "step_major": (step, np.asarray(step["boundary"], dtype=float))}
    for order, (results, curve) in profiles.items():
        for check in (_validate_tier1(results, reference),
                      _validate_tier2(results, reference, curve, boundary),
                      _validate_tier3(results, reference)):
            if not check.passed:
                raise ValueError(f"invalid {order} reference: {check.reason}")
    return profiles


def score_submission(output_payloads: dict[str, bytes], reference_payloads: dict[str, bytes]) -> ScoreReport:
    notes: list[str] = []
    profiles = _profiles(reference_payloads)
    reference_results, reference_boundary = profiles["path_major"]

    results_json_present = "results.json" in output_payloads
    boundary_present = "exercise_boundary_tier2.npy" in output_payloads
    if not results_json_present:
        return ScoreReport(
            score=0.0,
            results_json_present=False,
            boundary_present=boundary_present,
            results_json_valid=False,
            tier1=_fail("missing results.json"),
            tier2=_fail("missing results.json"),
            tier3=_fail("missing results.json"),
            notes=["results.json is required"],
        )

    try:
        results = _load_json(output_payloads["results.json"])
    except (ValueError, RecursionError) as exc:
        return ScoreReport(
            score=0.0,
            results_json_present=True,
            boundary_present=boundary_present,
            results_json_valid=False,
            tier1=_fail("results.json is not valid JSON"),
            tier2=_fail("results.json is not valid JSON"),
            tier3=_fail("results.json is not valid JSON"),
            notes=[str(exc)],
        )

    tier1 = _validate_tier1(results, reference_results)
    if tier1.passed:
        tier1 = _check_validation(results["tier1"], reference_results["tier1"]["bs_price"], tier1)
    tier2 = _fail("missing exercise_boundary_tier2.npy")
    if boundary_present:
        try:
            boundary = _load_npy(output_payloads["exercise_boundary_tier2.npy"])
        except (ValueError, EOFError, TypeError, OverflowError) as exc:
            tier2 = _fail(f"invalid exercise_boundary_tier2.npy: {exc}")
        else:
            tier2 = _validate_tier2(results, reference_results, boundary, reference_boundary)
            if tier2.passed:
                tier2 = _check_estimates("tier2", results["tier2"], profiles, tier2, boundary)
    tier3 = _validate_tier3(results, reference_results)
    if tier3.passed:
        tier3 = _check_estimates("tier3", results["tier3"], profiles, tier3)

    if tier1.passed and tier2.passed and tier3.passed:
        score = 1.0
    elif tier1.passed and tier2.passed:
        score = 0.5
    else:
        score = 0.0

    if "boundary_mae" in tier2.metrics:
        notes.append("boundary_mae: best aligned common-date error vs path-major reference; "
                     "seeded_boundary_mae: early exercise dates for the matching draw order")

    return ScoreReport(
        score=score,
        results_json_present=results_json_present,
        boundary_present=boundary_present,
        results_json_valid=True,
        tier1=tier1,
        tier2=tier2,
        tier3=tier3,
        notes=notes,
    )
