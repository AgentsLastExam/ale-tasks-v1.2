"""Score output/features.csv against the reference extraction and output/risk_scores.csv against
the hidden outcomes of the 210 held-out patients.

Full credit also requires independently refitting the submitted model recipe.

Features. features.csv must give, for the 420 patients with a mask (train_clinical.csv plus
prediction_ids.csv), the four Aerts-2014 signature features as PyRadiomics 3.1.0 computes them
with the settings the instruction lists. A patient matches when each of its four values lies
within 1% (relative) of the reference value, and at least 90% of the 420 patients must match.
The reference (assets/reference_features.csv) is v1.1's reference extraction
(features_all_real.csv) with those settings. Why 1% and 90% (calibration cases give each value):
PyRadiomics 3.1.0 in the Task image with the stated settings reproduces all 420 reference rows
exactly (relative difference 0); leaving out preCrop moves one wavelet value by 0.085% and no
other, correctMask or geometryTolerance alone gives identical values (the latter leaves 5
patients unextractable), and Compactness1 from PyRadiomics' shape class on an image loaded with
the settings, instead of from the extractor, stays within 0.5% (loaded without them, as one
model run did, it is up to 20% off for 54 patients). Settings that change the features fail:
PyRadiomics' defaults cannot extract 238 patients, whose masks miss their CT's geometry, and
resampling to 1 mm or a bin width of 10 puts every row outside 1%. Tables fabricated from mask
voxel counts or file sizes, even fit on the reference values themselves, match no patient within
1% and fewer than 2% within 10%. The 10% allowance absorbs a few patients an agent fails to
extract; a row for any other patient is ignored, and a missing row or a blank or non-numeric
value counts as a mismatch.

Risk scores. Harrell's C-index of `risk_score` against the held-out patients' survival must be
at least 0.55 (v1.1's own bar). A pair of patients counts when their survival times differ and
the one with the shorter time died; it is concordant when that patient has the higher risk
score, and equal scores count half. Constant scores give C = 0.5. The gates are v1.1's
verify_outputs.py, unchanged: exactly one row per held-out patient, no unknown, duplicate or
missing ID, every score a finite number. As in v1.1, the CSVs may carry a UTF-8 byte-order
mark, any column order and extra columns, and the ID column may also be named patient_id,
PatientId or id.

Pair counts and single-patient omissions describe fixed predictions. Refit uses only
the pristine image inputs, the trusted extraction cache and the public training outcomes.

A deliverable that fails a check scores 0 with the reason; anything else that goes wrong here
is a verifier error, never a silent 0. The hidden outcomes (assets/ground_truth.csv), the
reference features and the protocol that drew the split (assets/make_split.py) exist only in
the verifier.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

OUTPUT = Path("/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/output")
RISK = OUTPUT / "risk_scores.csv"
FEATURES = OUTPUT / "features.csv"
MODEL = OUTPUT / "model.json"
INPUT = OUTPUT.parent / "input"
TRUTH = Path("assets/ground_truth.csv")
REFERENCE = Path("assets/reference_features.csv")
PASS_THRESHOLD = 0.55
FEATURE_RTOL = 0.01
FEATURE_MIN_SHARE = 0.90
AERTS = (
    "original_firstorder_Energy",
    "original_shape_Compactness1",
    "original_glrlm_GrayLevelNonUniformity",
    "wavelet-HLH_glrlm_GrayLevelNonUniformity",
)
ID_COLUMNS = ("PatientID", "patient_id", "PatientId", "id")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def patient_id(row: dict[str, str]) -> str:
    for key in ID_COLUMNS:
        if key in row and row[key]:
            return row[key].strip()
    raise ValueError("missing patient id column")


def concordance_stats(durations: list[float], events: list[int], risks: list[float]) -> dict:
    """Omitting a patient removes exactly the pairs touching that patient."""
    concordant = 0
    tied = 0
    comparable = 0
    pair_counts = [0] * len(durations)
    pair_credits = [0.0] * len(durations)
    for early, duration in enumerate(durations):
        if not events[early]:
            continue
        for late, later_duration in enumerate(durations):
            if duration >= later_duration:
                continue
            comparable += 1
            credit = 0.0
            if risks[early] > risks[late]:
                concordant += 1
                credit = 1.0
            elif risks[early] == risks[late]:
                tied += 1
                credit = 0.5
            for patient in (early, late):
                pair_counts[patient] += 1
                pair_credits[patient] += credit

    total_credit = concordant + 0.5 * tied
    c_index = total_credit / comparable
    omissions = [
        (total_credit - credit) / (comparable - count)
        for count, credit in zip(pair_counts, pair_credits)
        if comparable > count
    ]
    return {
        "c_index": round(c_index, 6),
        "c_index_raw": c_index,
        "c_index_margin": c_index - PASS_THRESHOLD,
        "comparable_pairs": comparable,
        "concordant_pairs": concordant,
        "tied_risk_pairs": tied,
        "leave_one_out": {
            "evaluated": len(omissions),
            "min_c_index": min(omissions, default=None),
            "max_c_index": max(omissions, default=None),
            "threshold_flips": sum((value >= PASS_THRESHOLD) != (c_index >= PASS_THRESHOLD)
                                   for value in omissions),
        },
    }


def check_risk(truth: dict[str, tuple[float, int]]) -> tuple[tuple[dict, dict] | None, str | None]:
    if not RISK.is_file():
        return None, f"missing required file: {RISK}"
    try:
        rows = read_csv(RISK)
    except Exception as exc:  # the agent's file: unreadable, not UTF-8, not CSV
        return None, f"failed to read risk_scores.csv: {exc!r}"
    if len(rows) != len(truth):
        return None, f"risk_scores.csv has {len(rows)} rows, expected {len(truth)}"
    risks: dict[str, float] = {}
    evidence = {}
    for row in rows:
        try:
            pid = patient_id(row)
            value = float(row["risk_score"])
        except Exception as exc:
            return None, f"invalid risk_scores row: {exc!r}"
        if not math.isfinite(value):
            return None, f"non-finite risk_score for {pid}"
        if pid in risks:
            return None, f"duplicate patient id in risk_scores.csv: {pid}"
        if pid not in truth:
            return None, f"unknown patient id in risk_scores.csv: {pid}"
        risks[pid] = value
        evidence[pid] = row.get("fitted_score", value)
    return (risks, evidence), None


def check_fit(reference, submitted, evidence):
    if not MODEL.is_file():
        return 0, "missing model.json"
    from imaging import predictors
    from radiomic_model import RecipeError, predict, read_recipe

    try:
        recipe = read_recipe(MODEL)
        table = predictors(INPUT, recipe, reference)
        fitted = predict(recipe, INPUT, table)
    except RecipeError as exc:
        return 0, f"invalid model.json: {exc}"
    if fitted.keys() != submitted.keys():
        raise RuntimeError("verifier's prediction IDs and outcome IDs disagree")
    ordered = sorted(fitted, key=fitted.get)
    for first, second in zip(ordered, ordered[1:]):
        tied = fitted[first] == fitted[second]
        if submitted[first] > submitted[second] or tied != (submitted[first] == submitted[second]):
            return 0, "refit does not reproduce the submitted ranking and ties"
    try:
        evidence = {pid: float(value) for pid, value in evidence.items()}
    except (TypeError, ValueError) as exc:
        return 0, f"invalid fitted_score: {exc}"
    if not all(math.isfinite(value) for value in evidence.values()):
        return 0, "nonfinite fitted_score"
    anchor = ordered[0]
    span = fitted[ordered[-1]] - fitted[anchor]
    error = max(abs((evidence[pid] - evidence[anchor]) - (fitted[pid] - fitted[anchor])) for pid in fitted)
    if not math.isfinite(error) or error > 1e-5 * span:
        return 0, "scores do not reproduce the fitted scale; provide untransformed fitted_score for rescaled risks"
    return 1, f"refitted {len(recipe['models'])} model(s); fitted scores, ranking and ties reproduced"


def matches(value: str | None, ref: float) -> bool:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(x) and abs(x - ref) <= FEATURE_RTOL * abs(ref)


def check_features(reference: dict[str, dict[str, float]]) -> tuple[dict | None, str | None]:
    if not FEATURES.is_file():
        return None, f"missing required file: {FEATURES}"
    try:
        rows = read_csv(FEATURES)
    except Exception as exc:
        return None, f"failed to read features.csv: {exc!r}"
    header = set(rows[0]) if rows else set()
    missing = [c for c in AERTS if c not in header]
    if missing:
        return None, f"features.csv lacks column(s) {', '.join(missing)}"
    by_id: dict[str, dict[str, str]] = {}
    for row in rows:
        try:
            pid = patient_id(row)
        except ValueError as exc:
            return None, f"invalid features.csv row: {exc}"
        if pid in by_id:
            return None, f"duplicate patient id in features.csv: {pid}"
        by_id[pid] = row
    matched = sum(
        1
        for pid, ref in reference.items()
        if pid in by_id and all(matches(by_id[pid].get(name), ref[name]) for name in AERTS)
    )
    absent = len(reference.keys() - by_id.keys())
    return {
        "features_matched": matched,
        "feature_rows_missing": absent,
        "feature_rows_outside_tolerance_or_invalid": len(reference) - absent - matched,
        "feature_rows_extra": len(by_id.keys() - reference.keys()),
    }, None


def score() -> dict:
    truth = {
        row["PatientID"]: (float(row["survival_time_days"]), int(row["deadstatus.event"]))
        for row in read_csv(TRUTH)
    }
    reference = {row["PatientID"]: {name: float(row[name]) for name in AERTS} for row in read_csv(REFERENCE)}
    needed = math.ceil(FEATURE_MIN_SHARE * len(reference))

    result: dict = {"reward": 0.0, "fit_verified": 0,
                    "pass_threshold": PASS_THRESHOLD, "n_patients": len(truth),
                    "features_needed": needed, "n_feature_patients": len(reference)}
    reasons = []
    feature_stats, feature_failure = check_features(reference)
    if feature_stats is not None:
        result.update(feature_stats)
        matched = result["features_matched"]
        features_ok = matched >= needed
        reasons.append(f"features of {matched}/{len(reference)} patients within {FEATURE_RTOL:.0%} "
                       f"({'>=' if features_ok else '<'} {needed} needed)")
    else:
        features_ok = False
        reasons.append(feature_failure)
    risk_input, risk_failure = check_risk(truth)
    if risk_input is not None:
        risks, evidence = risk_input
        ids = sorted(truth)
        result.update(concordance_stats([truth[pid][0] for pid in ids], [truth[pid][1] for pid in ids],
                                        [risks[pid] for pid in ids]))
        c_index = result["c_index_raw"]
        risk_ok = c_index >= PASS_THRESHOLD
        reasons.append(f"C-index {c_index} {'>=' if risk_ok else '<'} {PASS_THRESHOLD}")
        result["fit_verified"], fit_reason = check_fit(reference, risks, evidence)
        reasons.append(fit_reason)
    else:
        risk_ok = False
        reasons.append(risk_failure)
    result["reward"] = 1.0 if features_ok and risk_ok and result["fit_verified"] else 0.0
    result["reason"] = "; ".join(reasons)
    return result


if __name__ == "__main__":
    from orbit_verify import write

    write(score())
