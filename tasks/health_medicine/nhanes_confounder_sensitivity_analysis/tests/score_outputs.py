"""Weighted partial scorer for nhanes_confounder_sensitivity_analysis (v1.1's six gates, fixed).

The weights are v1.1's:

  Gate 1 (0.15) - structure: the three analysis labels, each exactly once, and their formula strings
  Gate 2 (0.10) - subset participants: the unique ids equal the reference's id set, no id twice
  Gate 3 (0.30) - subset values, over the union of reference and submitted rows (the fraction F)
  Gate 4 (0.10) - summary n / events
  Gate 5 (0.25) - summary estimate, ci_low, ci_high, p_value, or_change and sddsrvyr_values cells
  Gate 6 (0.10) - metadata: the four text columns describe the instructed analysis

The exact column names and order of both files stay a prerequisite (0 without them).

Changes from v1.1, each answering an audited defect:

- Gate 3 compares every submitted row and every reference participant: a reference participant
  the subset lacks, a row whose id is not in the reference (fabricated, blank or from outside the
  LBXHP1 subset) and every repeat of an id count as 10 mismatched cells each, so
  F = matched cells / (10 x (submitted rows + reference ids never submitted)). v1.1 compared only
  the ids both files share, so one real row earned the whole 0.30.
- Gate 2 is passed when the submitted ids are unique and equal the reference id set (spec step 13,
  "exactly"); v1.1 compared the row count only.
- Constants copied from the instruction earn credit only in proportion to F: gate 1, gate 6 and the
  gate-5 cells whose value the instruction prescribes (the three sddsrvyr_values cells, "Set
  sddsrvyr_values to 1", and the two Model A or_change_pct_vs_modelA_subset cells, "Leave ...
  blank") are multiplied by F. An empty subset therefore scores 0; v1.1 paid about 0.30 for the
  contract's labels, formulas and metadata words alone.
- Summary rows may come in any order; each of the three labels must appear exactly once in exactly
  three rows (v1.1 also required the listed order, which the brief never states).
- The two Model A or_change_pct_vs_modelA_subset cells must be blank: a blank reference cell is
  compared with the submitted cell, where v1.1 skipped it. Blank there means empty or one of the
  missing-value markers pandas and R write or read as missing: NA, NaN, nan, null, None, N/A and
  <NA> (any letter case); a number such as 0 is a mismatch. Gate 5 thus has 18 cells, v1.1's 16 plus these two.
- A cell that is not a finite number (text such as NA, nan, inf, a missing field in a short row)
  is a mismatch where the reference holds a number, never an exception. The 0/1 indicators ulcer and nsaid_current also accept True
  and False in any letter case, as pandas writes a boolean column; the contract fixes no encoding.
- Gate 6 recognizes the standard values in the brief and common equivalents, including the
  reference's defined RXDDRUG shorthand. It checks exclusions together, not by proximity to
  an unrelated negation. These are bounded text checks, not a general natural-language judge.
- Diagnostics separate computed statistics from prescribed cells and retain the pre-Orbit score.

Numeric cells match at relative or absolute tolerance 1e-9, as in v1.1: every converged maximum
likelihood fit in Python (statsmodels Logit or GLM, Newton/IRLS) reproduces the reference within it.
"""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import asdict, dataclass
from typing import Any


SUBSET_COLUMNS = [
    "id",
    "age",
    "gender",
    "education",
    "bmi",
    "ulcer",
    "MM_count",
    "LBXHP1",
    "hpyl_lbxhp1_log1p",
    "nsaid_current",
    "n_meds_records",
]

SUMMARY_COLUMNS = [
    "analysis",
    "formula",
    "estimate",
    "ci_low",
    "ci_high",
    "p_value",
    "n",
    "events",
    "or_change_pct_vs_modelA_subset",
    "sddsrvyr_values",
    "hpylori_variable",
    "hpylori_transform",
    "nsaid_rule",
    "survey_weights_note",
]

SUMMARY_ANALYSES = [
    "Model A (base; full sample)",
    "Model A (base; LBXHP1 non-missing subset)",
    "Model B (+H. pylori index, NSAID)",
]

SUMMARY_FORMULAS = {
    "Model A (base; full sample)": "ulcer ~ MM_count + age + gender + education + bmi",
    "Model A (base; LBXHP1 non-missing subset)": "ulcer ~ MM_count + age + gender + education + bmi",
    "Model B (+H. pylori index, NSAID)": (
        "ulcer ~ MM_count + age + gender + education + bmi + log1p(LBXHP1) + nsaid_current"
    ),
}

SUBSET_NUMERIC_COLUMNS = [column for column in SUBSET_COLUMNS if column != "id"]
# 0/1 indicators whose cells may also be written True/False.
BOOLEAN_COLUMNS = {"ulcer", "nsaid_current"}

SUMMARY_COUNT_COLUMNS = ["n", "events"]
SUMMARY_STAT_COLUMNS = [
    "estimate",
    "ci_low",
    "ci_high",
    "p_value",
    "or_change_pct_vs_modelA_subset",
    "sddsrvyr_values",
]
# Cells whose value the instruction prescribes, credited in proportion to F: sddsrvyr_values ("Set
# sddsrvyr_values to 1") and every cell that is blank in the reference (the Model A change cells,
# "Leave ... blank").
PRESCRIBED_STAT_COLUMNS = {"sddsrvyr_values"}
# Missing-value markers that count as a blank cell where the reference is blank.
BLANK_MARKERS = {"", "na", "nan", "null", "none", "n/a", "<na>"}
SUMMARY_META_COLUMNS = [
    "hpylori_variable",
    "hpylori_transform",
    "nsaid_rule",
    "survey_weights_note",
]

NSAID_KEYWORDS = [
    "ibuprofen", "naproxen", "diclofenac", "indomethacin", "meloxicam", "celecoxib",
    "etodolac", "ketoprofen", "ketorolac", "piroxicam", "sulindac", "nabumetone",
    "flurbiprofen", "mefenamic", "fenoprofen", "tolmetin", "oxaprozin", "salsalate",
]

NUMERIC_TOLERANCE = 1e-9

WEIGHT_STRUCTURE = 0.15
WEIGHT_SUBSET_IDS = 0.10
WEIGHT_SUBSET_NUMERIC = 0.30
WEIGHT_SUMMARY_COUNTS = 0.10
WEIGHT_SUMMARY_STATS = 0.25
WEIGHT_METADATA = 0.10

# Metadata rules, applied to the lower-cased cell. The transform rule reads the cell with all
# whitespace removed, so "log( 1 + LBXHP1 )" and "log(1+LBXHP1)" are the same text.
METADATA_VARIABLE = re.compile(r"\blbxhp1\b")
METADATA_TRANSFORM = re.compile(
    r"(?:natural)?(?:log1p(?:(?:of)?\(?(?:lbxhp1|x)\)?)?"
    r"|(?:log(?:arithm)?|ln)(?:of)?[(\[]?"
    r"(?:(?:1(?:\.0+)?|one)(?:\+|plus)(?:lbxhp1|x)"
    r"|(?:lbxhp1|x)(?:\+|plus)(?:1(?:\.0+)?|one))[)\]]?)"
)
METADATA_NSAID_REFERENCE = re.compile(
    r"\b(?:output_contract|nsaid_keywords|contract|task_spec|brief|step[- ]12|"
    r"(?:nsaid|keyword) list|nsaid keywords?|listed|specified|provided|18|eighteen)\b"
)
DESIGN_TERMS = r"\b(?:weights|psu|strata)\b"
DESIGN_LIST = rf"{DESIGN_TERMS}(?:(?:[, /&]|\b(?:and|or|nor)\b)+{DESIGN_TERMS})*"
DESIGN_EXCLUSION = re.compile(
    rf"\b(?:no|without|neither|excluding|ignoring|omitting|did not use) (?:the )?{DESIGN_LIST}"
    rf"|{DESIGN_LIST}[: =]+(?:(?:were|are|was|is) )?(?:also )?"
    r"(?:none|unused|ignored|omitted|excluded|not (?:used|applied|included|incorporated))\b"
)


def _nsaid_rule_matches(note: str) -> bool:
    prefix = "rxddrug keyword match:"
    if note.startswith(prefix):
        names = re.split(r"\s*[,;]\s*", note[len(prefix):].strip())
        return sorted(names) == sorted(NSAID_KEYWORDS)

    note = re.sub(r"\bnot (?:an? )?exact (?:name )?match(?:ing)?\b", "", note)
    if re.search(r"\b(?:case[- ]sensitive|exact[- ](?:name|match\w*)|whole[- ](?:name|word)|"
                 r"(?:no|not) (?:a |any )?(?:substrings?|case[- ]insensitive)|"
                 r"(?:all|every|first) (?:medication )?(?:row|record)s? (?:must|only)|"
                 r"subset of|only [0-9]+ of)\b", note):
        return False
    insensitive = re.search(r"\b(?:case[- ]insensitive(?:ly)?|ignor(?:e|ing) case|casefold|lowercase\w*)\b", note)
    substring = re.search(r"\b(?:substrings?|contains?|containing)\b", note)
    words = set(re.findall(r"[a-z]+", note))
    named = words.intersection(NSAID_KEYWORDS)
    if not insensitive or not substring:
        return False
    if len(named) == len(NSAID_KEYWORDS):
        return True
    examples = re.search(r"\betc\b|\be\.g\.|for example|such as|\.\.\.", note)
    return bool(METADATA_NSAID_REFERENCE.search(note) and (not named or examples))


def _survey_exclusions_match(note: str) -> bool:
    if re.search(r"\bnot (?:un|non)[- ]?weighted\b", note):
        return False
    note = re.sub(r"\b(?:(?:un|non)[- ]?weighted|not (?:survey[- ])?weighted)\b", "no weights;", note)
    note = re.sub(r"\b(?:(?:survey|sampling|sample) )?weights?\b(?: \(wtmec2yr\))?|\bwtmec2yr\b", "weights", note)
    note = re.sub(r"\b(?:sdmvpsu|psus?|primary sampling units?)\b", "psu", note)
    note = re.sub(r"\b(?:sdmvstra|stratum|stratification)\b", "strata", note)
    note = re.sub(r"\b(?:survey )?design variables |[()]", "", note)
    excluded = set()
    for match in DESIGN_EXCLUSION.finditer(note):
        excluded.update(re.findall(DESIGN_TERMS, match.group()))
    remaining = DESIGN_EXCLUSION.sub("", note)
    conflicting = re.search(rf"{DESIGN_TERMS}|\b(?:weighted|clustered|stratified)\b", remaining)
    return excluded == {"weights", "psu", "strata"} and not conflicting


@dataclass
class ScoreResult:
    score: float
    passed: bool
    reason: str
    hard_gate: str | None
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class _Bad:
    """A cell that is not a number: matches nothing, not even another bad cell."""

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return "BAD"


BAD = _Bad()


def _read_csv(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿"), newline=""))
    if reader.fieldnames is None:
        raise ValueError("CSV has no header row")
    return list(reader.fieldnames), list(reader)


def _cell(row: dict[str, Any], column: str) -> str | None:
    """The cell as text; None when a short row has no field there."""
    value = row.get(column)
    return value if isinstance(value, str) else None


def _parse_number(value: str | None, *, boolean: bool = False) -> float | None | _Bad:
    """A finite float, None for a blank cell, or BAD."""
    if value is None:
        return BAD
    stripped = value.strip()
    if stripped == "":
        return None
    if boolean and stripped.lower() in ("true", "false"):
        return 1.0 if stripped.lower() == "true" else 0.0
    try:
        number = float(stripped)
    except ValueError:
        return BAD
    if not math.isfinite(number):
        return BAD
    return number


def _numeric_match(candidate_raw: str | None, reference_raw: str | None, *, boolean: bool = False) -> bool:
    reference = _parse_number(reference_raw, boolean=boolean)
    if reference is None:
        return candidate_raw is not None and candidate_raw.strip().lower() in BLANK_MARKERS
    candidate = _parse_number(candidate_raw, boolean=boolean)
    if candidate is BAD or reference is BAD:
        return False
    if candidate is None or reference is None:
        return candidate is None and reference is None
    return math.isclose(candidate, reference, rel_tol=NUMERIC_TOLERANCE, abs_tol=NUMERIC_TOLERANCE)


def _metadata_semantic_match(column: str, candidate_value: str | None) -> bool:
    if not isinstance(candidate_value, str):
        return False
    lower = " ".join(candidate_value.lower().split()).rstrip(".")
    if column == "hpylori_variable":
        return bool(METADATA_VARIABLE.search(lower)) and not re.search(r"\b(?:not|unused|instead|lbxcrp)\b", lower)
    if column == "hpylori_transform":
        return bool(METADATA_TRANSFORM.fullmatch(lower.replace(" ", "")))
    if column == "nsaid_rule":
        return _nsaid_rule_matches(lower)
    if column == "survey_weights_note":
        return _survey_exclusions_match(lower)
    return False


def _echo(value: Any) -> Any:
    """A JSON-safe, bounded copy of a submitted cell for the report."""
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    return text if len(text) <= 200 else text[:200] + "..."


def _score_subset_union(
    candidate_rows: list[dict[str, Any]],
    reference_rows: list[dict[str, Any]],
) -> tuple[float, bool, dict[str, Any]]:
    """Gate 3's fraction F over the union of rows, and gate 2's id-set check."""
    ref_by_id = {row["id"].strip(): row for row in reference_rows}
    if len(ref_by_id) != len(reference_rows):
        raise ValueError("reference subset repeats an id")
    width = len(SUBSET_NUMERIC_COLUMNS)

    seen: set[str] = set()
    matches = 0
    extra_rows = 0
    repeated_rows = 0
    first_mismatch = None
    for row in candidate_rows:
        raw_id = _cell(row, "id")
        sid = raw_id.strip() if raw_id is not None else ""
        if sid in seen:
            repeated_rows += 1
        elif sid not in ref_by_id:
            extra_rows += 1
        else:
            ref_row = ref_by_id[sid]
            for col in SUBSET_NUMERIC_COLUMNS:
                if _numeric_match(_cell(row, col), ref_row[col], boolean=col in BOOLEAN_COLUMNS):
                    matches += 1
                elif first_mismatch is None:
                    first_mismatch = {
                        "id": _echo(sid),
                        "column": col,
                        "candidate": _echo(_cell(row, col)),
                        "reference": ref_row[col],
                    }
        seen.add(sid)

    missing_ids = len(set(ref_by_id) - seen)
    total = width * (len(candidate_rows) + missing_ids)
    fraction = matches / total if total else 0.0
    ids_exact = repeated_rows == 0 and extra_rows == 0 and missing_ids == 0 and len(candidate_rows) > 0
    details: dict[str, Any] = {
        "reference_ids": len(ref_by_id),
        "submitted_rows": len(candidate_rows),
        "rows_with_reference_id": len(candidate_rows) - extra_rows - repeated_rows,
        "rows_with_other_id": extra_rows,
        "repeated_id_rows": repeated_rows,
        "reference_ids_missing": missing_ids,
        "cells_compared": total,
        "cells_matched": matches,
        "fraction": fraction,
    }
    if first_mismatch:
        details["first_mismatch"] = first_mismatch
    return fraction, ids_exact, details


def _score_summary_numeric(
    cand_by_label: dict[str, dict[str, Any]],
    reference_rows: list[dict[str, Any]],
    columns: list[str],
) -> tuple[int, int, int, dict[str, Any]]:
    """(matched cells, matched prescribed cells, cells, details).

    Prescribed cells are those in PRESCRIBED_STAT_COLUMNS and those blank in the reference.
    """
    ref_by_label = {row["analysis"]: row for row in reference_rows}
    total = 0
    matched = 0
    matched_prescribed = 0
    computed_total = 0
    first_mismatch = None
    for analysis in SUMMARY_ANALYSES:
        cand_row = cand_by_label[analysis]
        ref_row = ref_by_label[analysis]
        for col in columns:
            total += 1
            prescribed = col in PRESCRIBED_STAT_COLUMNS or ref_row[col].strip() == ""
            if not prescribed:
                computed_total += 1
            if _numeric_match(_cell(cand_row, col), ref_row[col]):
                if prescribed:
                    matched_prescribed += 1
                else:
                    matched += 1
            elif first_mismatch is None:
                first_mismatch = {
                    "analysis": analysis,
                    "column": col,
                    "candidate": _echo(_cell(cand_row, col)),
                    "reference": ref_row[col],
                }
    details: dict[str, Any] = {"total": total, "matches": matched + matched_prescribed}
    if columns == SUMMARY_STAT_COLUMNS:
        details.update(computed_matches=matched, computed_total=computed_total,
                       computed_fraction=matched / computed_total,
                       prescribed_matches=matched_prescribed, prescribed_total=total - computed_total)
    if first_mismatch:
        details["first_mismatch"] = first_mismatch
    return matched, matched_prescribed, total, details


def _score_metadata_semantic(cand_by_label: dict[str, dict[str, Any]]) -> tuple[float, dict[str, Any]]:
    total = 0
    matches = 0
    mismatches: list[dict[str, Any]] = []
    for analysis in SUMMARY_ANALYSES:
        row = cand_by_label[analysis]
        for col in SUMMARY_META_COLUMNS:
            total += 1
            if _metadata_semantic_match(col, _cell(row, col)):
                matches += 1
            else:
                mismatches.append({"analysis": analysis, "column": col, "candidate": _echo(_cell(row, col))})
    fraction = matches / total if total else 0.0
    details: dict[str, Any] = {"total": total, "matches": matches, "fraction": fraction}
    if mismatches:
        details["mismatches"] = mismatches[:3]
    return fraction, details


def score_output_bundle(
    *,
    candidate_subset_csv: str,
    candidate_summary_csv: str,
    reference_subset_csv: str,
    reference_summary_csv: str,
) -> ScoreResult:
    # The reference must be well formed; a broken reference is a verifier error, not a score.
    ref_sub_cols, ref_sub_rows = _read_csv(reference_subset_csv)
    ref_sum_cols, ref_sum_rows = _read_csv(reference_summary_csv)
    if ref_sub_cols != SUBSET_COLUMNS or ref_sum_cols != SUMMARY_COLUMNS:
        raise ValueError("reference schema mismatch")
    if sorted(row["analysis"] for row in ref_sum_rows) != sorted(SUMMARY_ANALYSES):
        raise ValueError("reference summary labels mismatch")

    # Hard prerequisite: parse + schema ------------------------------------------
    try:
        cand_sub_cols, cand_sub_rows = _read_csv(candidate_subset_csv)
        cand_sum_cols, cand_sum_rows = _read_csv(candidate_summary_csv)
    except (csv.Error, ValueError) as exc:
        return ScoreResult(0.0, False, f"csv_parse_error: {_echo(exc)}", "csv_parse", {})

    for label, observed, expected in [
        ("subset_schema", cand_sub_cols, SUBSET_COLUMNS),
        ("summary_schema", cand_sum_cols, SUMMARY_COLUMNS),
    ]:
        if observed != expected:
            return ScoreResult(
                0.0, False, f"{label}_mismatch", label,
                {"expected": expected, "observed": [_echo(name) for name in observed[:40]]},
            )

    gate_details: dict[str, Any] = {}

    # Gates 2 and 3 - subset over the union of ids --------------------------------
    subset_fraction, ids_exact, subset_det = _score_subset_union(cand_sub_rows, ref_sub_rows)
    ids_score = 1.0 if ids_exact else 0.0
    gate_details["subset_ids"] = {"gate_score": ids_score}
    subset_det["gate_score"] = subset_fraction
    gate_details["subset_numeric"] = subset_det

    # Gate 1 - structure (labels in any order, each exactly once; formulas) -------
    cand_analyses = [(_cell(row, "analysis") or "").strip() for row in cand_sum_rows]
    labels_ok = sorted(cand_analyses) == sorted(SUMMARY_ANALYSES)
    cand_by_label = {label: row for label, row in zip(cand_analyses, cand_sum_rows)}
    formulas_ok = labels_ok and all(
        (_cell(cand_by_label[label], "formula") or "").strip() == SUMMARY_FORMULAS[label]
        for label in SUMMARY_ANALYSES
    )
    structure_raw = (0.5 if labels_ok else 0.0) + (0.5 if formulas_ok else 0.0)
    structure_score = structure_raw * subset_fraction
    gate_details["structure"] = {
        "labels_ok": labels_ok,
        "formulas_ok": formulas_ok,
        "unscaled": structure_raw,
        "gate_score": structure_score,
    }

    # Gate 4 - summary n / events ---------------------------------------------------
    if labels_ok:
        counts_matched, _, counts_total, counts_det = _score_summary_numeric(
            cand_by_label, ref_sum_rows, SUMMARY_COUNT_COLUMNS,
        )
        counts_score = counts_matched / counts_total
    else:
        counts_score, counts_det = 0.0, {"skipped": "labels_mismatch"}
    counts_det["gate_score"] = counts_score
    gate_details["summary_counts"] = counts_det

    # Gate 5 - summary estimate / CI / p / or_change / sddsrvyr ----------------------
    if labels_ok:
        stats_matched, prescribed_matched, stats_total, stats_det = _score_summary_numeric(
            cand_by_label, ref_sum_rows, SUMMARY_STAT_COLUMNS,
        )
        stats_score = (stats_matched + prescribed_matched * subset_fraction) / stats_total
        stats_det["computed_subtotal"] = WEIGHT_SUMMARY_STATS * stats_matched / stats_total
        stats_det["computed_maximum"] = WEIGHT_SUMMARY_STATS * stats_det["computed_total"] / stats_total
    else:
        stats_score, stats_det = 0.0, {"skipped": "labels_mismatch", "computed_subtotal": 0.0}
    stats_det["gate_score"] = stats_score
    gate_details["summary_stats"] = stats_det

    # Gate 6 - metadata ----------------------------------------------------------------
    if labels_ok:
        meta_raw, meta_det = _score_metadata_semantic(cand_by_label)
    else:
        meta_raw, meta_det = 0.0, {"skipped": "labels_mismatch"}
    meta_score = meta_raw * subset_fraction
    meta_det["unscaled"] = meta_raw
    meta_det["gate_score"] = meta_score
    gate_details["metadata"] = meta_det

    # Final weighted sum, clamped to [0, 1] ------------------------------------------
    weighted = (
        WEIGHT_STRUCTURE * structure_score
        + WEIGHT_SUBSET_IDS * ids_score
        + WEIGHT_SUBSET_NUMERIC * subset_fraction
        + WEIGHT_SUMMARY_COUNTS * counts_score
        + WEIGHT_SUMMARY_STATS * stats_score
        + WEIGHT_METADATA * meta_score
    )
    final_score = round(min(1.0, max(0.0, weighted)), 6)

    passed = all(gate["gate_score"] == 1.0 for gate in gate_details.values())
    if passed:
        reason = "exact_match_within_tolerance"
        hard_gate = None
    else:
        worst = min(gate_details, key=lambda k: gate_details[k].get("gate_score", 0))
        reason = f"partial_match (worst_gate={worst})"
        hard_gate = reason
        if labels_ok:
            reason += f"; computed statistics matched: {stats_matched}/{stats_det['computed_total']}"

    return ScoreResult(
        score=final_score,
        passed=passed,
        reason=reason,
        hard_gate=hard_gate,
        details=gate_details,
    )
