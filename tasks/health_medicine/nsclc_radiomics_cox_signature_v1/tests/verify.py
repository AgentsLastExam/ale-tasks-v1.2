"""Score output/features.csv against the reference extraction and output/risk_scores.csv against
the hidden outcomes of the 210 held-out patients.

The instruction states the rule: the task passes when both checks hold.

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

Why 0.55 on this hold-out: with the features check in place the bar only has to tell a model
that ranks patients from one that does not; 6 of 1000 uniformly random score vectors reach it
(the 99th percentile is 0.5474). Every honest model tried passes (the reference recipe 0.5764,
log tumour volume 0.5798, LASSO-Cox 0.5523, gradient boosting 0.5566) except a first-order-only
model (0.5258), a known honest failure with 210 patients, whose C has a standard error of about
0.02. Rankings by tumour size or by NIfTI header fields also reach 0.55; with a correct
features table they pass.

A deliverable that fails a check scores 0 with the reason; anything else that goes wrong here
is a verifier error, never a silent 0. The hidden outcomes (assets/ground_truth.csv), the
reference features and the protocol that drew the split (assets/make_split.py) exist only in
the verifier.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

from orbit_verify import write

OUTPUT = Path("/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/output")
RISK = OUTPUT / "risk_scores.csv"
FEATURES = OUTPUT / "features.csv"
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


def harrell_c_index(durations: list[float], events: list[int], risks: list[float]) -> float:
    concordant = 0.0
    comparable = 0
    n = len(durations)
    for i in range(n):
        for j in range(i + 1, n):
            if durations[i] == durations[j]:
                continue
            early, late = (i, j) if durations[i] < durations[j] else (j, i)
            if events[early] == 0:
                continue
            comparable += 1
            if risks[early] > risks[late]:
                concordant += 1.0
            elif risks[early] == risks[late]:
                concordant += 0.5
    return concordant / comparable


def check_risk(truth: dict[str, tuple[float, int]]) -> tuple[float | None, str | None]:
    """The C-index, or None and the gate the file fails."""
    if not RISK.is_file():
        return None, f"missing required file: {RISK}"
    try:
        rows = read_csv(RISK)
    except Exception as exc:  # the agent's file: unreadable, not UTF-8, not CSV
        return None, f"failed to read risk_scores.csv: {exc!r}"
    if len(rows) != len(truth):
        return None, f"risk_scores.csv has {len(rows)} rows, expected {len(truth)}"
    risks: dict[str, float] = {}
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
    ids = sorted(truth)
    return harrell_c_index([truth[p][0] for p in ids], [truth[p][1] for p in ids], [risks[p] for p in ids]), None


def matches(value: str | None, ref: float) -> bool:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(x) and abs(x - ref) <= FEATURE_RTOL * abs(ref)


def check_features(reference: dict[str, dict[str, float]]) -> tuple[int | None, str | None]:
    """The number of reference patients whose four features match, or None and why the file fails."""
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
    return matched, None


def score() -> dict:
    truth = {
        row["PatientID"]: (float(row["survival_time_days"]), int(row["deadstatus.event"]))
        for row in read_csv(TRUTH)
    }
    reference = {row["PatientID"]: {name: float(row[name]) for name in AERTS} for row in read_csv(REFERENCE)}
    needed = math.ceil(FEATURE_MIN_SHARE * len(reference))

    result: dict = {"reward": 0.0, "pass_threshold": PASS_THRESHOLD, "n_patients": len(truth),
                    "features_needed": needed, "n_feature_patients": len(reference)}
    reasons = []
    matched, feature_failure = check_features(reference)
    if matched is not None:
        result["features_matched"] = matched
        features_ok = matched >= needed
        reasons.append(f"features of {matched}/{len(reference)} patients within {FEATURE_RTOL:.0%} "
                       f"({'>=' if features_ok else '<'} {needed} needed)")
    else:
        features_ok = False
        reasons.append(feature_failure)
    c_index, risk_failure = check_risk(truth)
    if c_index is not None:
        result["c_index"] = round(c_index, 6)
        risk_ok = c_index >= PASS_THRESHOLD
        reasons.append(f"C-index {c_index:.6f} {'>=' if risk_ok else '<'} {PASS_THRESHOLD}")
    else:
        risk_ok = False
        reasons.append(risk_failure)
    result["reward"] = 1.0 if features_ok and risk_ok else 0.0
    result["reason"] = "; ".join(reasons)
    return result


write(score())
