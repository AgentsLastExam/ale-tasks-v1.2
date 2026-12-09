"""Scorer for causal_ihdp_ite_estimation_6a_v1: v1.1's scripts/score_outputs.py, rebuilt.

score_output_bundle() takes the bytes of output.csv and of the four required artifacts (None
for a file that is missing or not a regular file) and the hidden gold table. Every file is
agent data: whatever it holds, the result is a score or a failure reason, never an exception.

Kept from v1.1:
- output.csv must parse as CSV with exactly the columns replication,unit_id,mu0_hat,mu1_hat,
  ite_hat; integer-valued finite keys; numeric, finite values; no duplicate keys; the keys of
  the hidden table exactly; ite_hat = mu1_hat - mu0_hat (numpy.allclose, atol 1e-6, rtol 1e-5).
  Any failure is a 0 with the reason.
- The metric: for each replication the root mean squared error of ite_hat against mu1 - mu0,
  averaged over the 100 replications (mean sqrt(epsilon_PEHE)); reward 1 - metric / 2.80,
  clamped to [0, 1].
- The artifact rules, which task_brief.md and task_readme.md state (validate_artifacts).

Changed from v1.1:
- The artifact rules are a gate: any failure scores 0. v1.1 computed them and ignored them.
  Three rules accept a superset of what v1.1 accepted, so that the gate wrongs no output the
  rules mean to allow: overlap_diagnostics.csv needs replications 1-100 among its rows (v1.1:
  exactly 100 distinct values, which rejected an extra pooled row), the at-least-5-bins rule
  counts only replications 1-100, and `selected` also accepts t/f, y/n and 1.0/0.0.
- v1.1's two constant-effect-collapse checks are reported, not gated: the instruction does not
  state them, and a collapsed prediction already has a metric of at least 2.93, so reward 0.
- The metric is rounded to 1e-9 before the reward is computed, so that predictions equal to
  the gold (metric 3.9e-16 after the CSV round trip) score exactly 1.
- Files are decoded as UTF-8, with or without a byte-order mark; anything else is unreadable.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_OUTPUT_COLUMNS = ["replication", "unit_id", "mu0_hat", "mu1_hat", "ite_hat"]
REQUIRED_GOLD_COLUMNS = ["replication", "unit_id", "mu0", "mu1"]
REQUIRED_MODEL_SELECTION_COLUMNS = ["candidate_id", "method_name", "selection_objective", "selected", "valid_rows"]
REQUIRED_OVERLAP_COLUMNS = ["replication", "bin_id", "propensity_mean", "n_treated", "n_control"]
REQUIRED_SUBGROUP_COLUMNS = ["subgroup_name", "subgroup_value", "n", "mean_ite_hat", "std_ite_hat"]
REPLICATIONS = range(1, 101)

PASS_THRESHOLD = 2.80
CONSISTENCY_TOL = 1e-6
CONSTANT_STD_TOL = 1e-3
ROUND_DECIMALS = 6
METRIC_DECIMALS = 9
MIN_NOTES_CHARS = 100
MIN_BINS = 5
NOTES_KEYWORDS = ("method", "validation", "overlap", "subgroup")
BOOLEANS = {
    "true": True, "t": True, "yes": True, "y": True, "1": True, "1.0": True,
    "false": False, "f": False, "no": False, "n": False, "0": False, "0.0": False,
}


@dataclass
class ScoreResult:
    reward: float
    reason: str
    metric: float | None = None
    invalidators: list[str] = field(default_factory=list)
    constant_effect_flags: list[str] = field(default_factory=list)
    replication_scores: list[float] = field(default_factory=list)


def _decode(data: bytes) -> str | None:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def _csv(data: bytes | None) -> pd.DataFrame | None:
    """The file as a table, or None when it is missing, not UTF-8 or not CSV."""
    if data is None:
        return None
    text = _decode(data)
    if text is None:
        return None
    try:
        return pd.read_csv(io.StringIO(text))
    except Exception:  # agent data: any parse failure is an unreadable file
        return None


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").astype(float)


def load_gold(data: bytes) -> pd.DataFrame:
    """The hidden table; a problem here is the verifier's, so it raises."""
    gold = pd.read_csv(io.StringIO(data.decode("utf-8")))
    if list(gold.columns) != REQUIRED_GOLD_COLUMNS:
        raise ValueError(f"gold columns {list(gold.columns)}")
    values = gold.apply(pd.to_numeric, errors="raise").astype(float)
    if not np.isfinite(values.to_numpy()).all():
        raise ValueError("gold has non-finite values")
    keys = values[["replication", "unit_id"]]
    if not (keys == keys.round()).all().all() or keys.duplicated().any():
        raise ValueError("gold keys are not unique integers")
    gold = values.copy()
    gold[["replication", "unit_id"]] = keys.astype(np.int64)
    if sorted(gold.replication.unique()) != list(REPLICATIONS):
        raise ValueError("gold does not hold replications 1-100")
    return gold


def _parse_predictions(data: bytes | None) -> tuple[pd.DataFrame | None, str]:
    if data is None:
        return None, "output.csv is missing or not a regular file"
    predictions = _csv(data)
    if predictions is None:
        return None, "output.csv is not a readable UTF-8 CSV file"
    if list(predictions.columns) != REQUIRED_OUTPUT_COLUMNS:
        return None, f"output.csv columns are {[str(c) for c in predictions.columns][:10]}, not {REQUIRED_OUTPUT_COLUMNS}"
    if predictions.empty:
        return None, "output.csv has no rows"
    keys = predictions[["replication", "unit_id"]].apply(_numeric)
    if keys.isna().any().any():
        return None, "output.csv has non-numeric keys"
    if not np.isfinite(keys.to_numpy()).all():
        return None, "output.csv has non-finite keys"
    if not np.array_equal(keys.to_numpy(), np.round(keys.to_numpy())) or (keys.abs() > 2**53).any().any():
        return None, "output.csv has non-integer keys"
    if predictions.isna().any().any():
        return None, "output.csv has missing values"
    values = predictions[["mu0_hat", "mu1_hat", "ite_hat"]].apply(_numeric)
    if values.isna().any().any():
        return None, "output.csv has non-numeric values"
    if not np.isfinite(values.to_numpy()).all():
        return None, "output.csv has non-finite values"
    table = pd.concat([keys.astype(np.int64), values], axis=1)
    if table.duplicated(subset=["replication", "unit_id"]).any():
        return None, "output.csv has duplicate (replication, unit_id) keys"
    if not np.allclose(table.ite_hat.to_numpy(), (table.mu1_hat - table.mu0_hat).to_numpy(), atol=CONSISTENCY_TOL):
        return None, "ite_hat differs from mu1_hat - mu0_hat"
    return table, ""


def validate_artifacts(model_selection: bytes | None, overlap: bytes | None, subgroup: bytes | None,
                       run_notes: bytes | None) -> list[str]:
    """The artifact rules of task_brief.md and task_readme.md; each failure is one message."""
    invalidators: list[str] = []

    if model_selection is None:
        invalidators.append("Missing artifacts/model_selection.csv")
    else:
        table = _csv(model_selection)
        if table is None or table.empty or not set(REQUIRED_MODEL_SELECTION_COLUMNS) <= set(table.columns):
            invalidators.append("Malformed artifacts/model_selection.csv")
        else:
            selected = table["selected"].astype(str).str.strip().str.lower().map(BOOLEANS)
            if selected.isna().any():
                invalidators.append("Malformed artifacts/model_selection.csv: selected must be boolean-like")
            if table["candidate_id"].astype(str).nunique() < 2:
                invalidators.append("Low-signal model_selection.csv: fewer than 2 candidate rows")
            if int((selected == True).sum()) != 1:  # noqa: E712 (object dtype with NaN)
                invalidators.append("Malformed artifacts/model_selection.csv: exactly 1 selected row required")
            objective = _numeric(table["selection_objective"])
            if objective.isna().any() or not np.isfinite(objective.to_numpy()).all():
                invalidators.append("Malformed artifacts/model_selection.csv: non-finite selection_objective")
            valid_rows = _numeric(table["valid_rows"])
            if valid_rows.isna().any() or not (valid_rows > 0).all():
                invalidators.append("Malformed artifacts/model_selection.csv: valid_rows must be positive")

    if overlap is None:
        invalidators.append("Missing artifacts/overlap_diagnostics.csv")
    else:
        table = _csv(overlap)
        if table is None or table.empty or not set(REQUIRED_OVERLAP_COLUMNS) <= set(table.columns):
            invalidators.append("Malformed artifacts/overlap_diagnostics.csv")
        else:
            replication = _numeric(table["replication"])
            present = {int(r) for r in replication.dropna().unique() if np.isfinite(r) and r == round(r)}
            missing = [r for r in REPLICATIONS if r not in present]
            if missing:
                invalidators.append(
                    f"Low-signal overlap_diagnostics.csv: all 100 replications must appear ({len(missing)} of 1-100 missing)")
            scored = replication.isin(list(REPLICATIONS))
            bins = table.loc[scored, "bin_id"].groupby(replication[scored].astype(int)).nunique()
            if (bins < MIN_BINS).any():
                invalidators.append("Low-signal overlap_diagnostics.csv: at least 5 bins per replication required")
            propensity = _numeric(table["propensity_mean"])
            if propensity.isna().any() or not ((propensity >= 0) & (propensity <= 1)).all():
                invalidators.append("Malformed artifacts/overlap_diagnostics.csv: propensity_mean must be in [0, 1]")
            treated, control = _numeric(table["n_treated"]), _numeric(table["n_control"])
            if treated.isna().any() or control.isna().any() or (treated < 0).any() or (control < 0).any():
                invalidators.append("Malformed artifacts/overlap_diagnostics.csv: counts must be non-negative")

    if subgroup is None:
        invalidators.append("Missing artifacts/subgroup_ite.csv")
    else:
        table = _csv(subgroup)
        if table is None or table.empty or not set(REQUIRED_SUBGROUP_COLUMNS) <= set(table.columns):
            invalidators.append("Malformed artifacts/subgroup_ite.csv")
        else:
            if table["subgroup_name"].astype(str).nunique() < 2:
                invalidators.append("Low-signal subgroup_ite.csv: at least 2 distinct subgroup_name values required")
            n = _numeric(table["n"])
            summaries = np.c_[_numeric(table["mean_ite_hat"]).to_numpy(), _numeric(table["std_ite_hat"]).to_numpy()]
            if n.isna().any() or (n <= 0).any() or not np.isfinite(summaries).all():
                invalidators.append("Malformed artifacts/subgroup_ite.csv: invalid numeric content")

    if run_notes is None:
        invalidators.append("Missing artifacts/run_notes.txt")
    else:
        notes = run_notes.decode("utf-8-sig", errors="replace")
        if len(notes.strip()) < MIN_NOTES_CHARS:
            invalidators.append("Low-signal artifacts/run_notes.txt: must contain at least 100 characters")
        lowered = notes.lower()
        for keyword in NOTES_KEYWORDS:
            if keyword not in lowered:
                invalidators.append(f"Low-signal artifacts/run_notes.txt: missing keyword '{keyword}'")

    return invalidators


def constant_effect_flags(predictions: pd.DataFrame) -> list[str]:
    """v1.1's collapse checks, reported only."""
    flags = []
    spread = predictions.groupby("replication")["ite_hat"].std(ddof=0).fillna(0.0)
    if float((spread < CONSTANT_STD_TOL).mean()) > 0.90:
        flags.append("Constant-effect collapse: >90% of replications have std(ite_hat) < 1e-3")
    rounded = predictions["ite_hat"].round(ROUND_DECIMALS)
    if float(rounded.value_counts(normalize=True).iloc[0]) > 0.95:
        flags.append("Constant-effect collapse: >95% of ite_hat values are identical after rounding to 6 decimals")
    return flags


def score_output_bundle(*, output_csv: bytes | None, gold: pd.DataFrame, model_selection: bytes | None,
                        overlap: bytes | None, subgroup: bytes | None, run_notes: bytes | None) -> ScoreResult:
    predictions, reason = _parse_predictions(output_csv)
    if predictions is None:
        return ScoreResult(0.0, reason)
    merged = gold.merge(predictions, on=["replication", "unit_id"], how="outer", indicator=True)
    if not (merged["_merge"] == "both").all():
        counts = merged["_merge"].value_counts()
        return ScoreResult(0.0, f"output.csv keys differ from the hidden test: {int(counts.get('left_only', 0))} "
                                f"missing, {int(counts.get('right_only', 0))} extra")
    scores = []
    for _, rows in merged.groupby("replication", sort=True):
        scores.append(float(np.sqrt(np.mean(((rows.mu1 - rows.mu0) - rows.ite_hat) ** 2))))
    metric = round(float(np.mean(scores)), METRIC_DECIMALS)
    result = ScoreResult(
        reward=max(0.0, min(1.0, 1.0 - metric / PASS_THRESHOLD)),
        reason="ok",
        metric=metric,
        invalidators=validate_artifacts(model_selection, overlap, subgroup, run_notes),
        constant_effect_flags=constant_effect_flags(predictions),
        replication_scores=[round(s, METRIC_DECIMALS) for s in scores],
    )
    if result.invalidators:
        result.reward = 0.0
        result.reason = f"artifact rule failed: {result.invalidators[0]}"
    elif metric >= PASS_THRESHOLD:
        result.reason = f"mean sqrt(epsilon_PEHE) {metric:.6f} >= {PASS_THRESHOLD:.2f}"
    return result
