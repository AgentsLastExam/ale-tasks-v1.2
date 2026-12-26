"""Score reliability_indices.json against the reference (v1.1's scripts/verify_reliability_indices.py, revised).

Scoring is v1.1's: every top-level scalar and every cell of the three section tables is one leaf
(1577 for this feeder) and the raw score is the share of correct leaves. Table rows are matched to
reference rows one to one by a maximum-weight assignment over their correct leaves; rows beyond the
reference's count add their fields to the denominator. data_quality and missing_exposure_terms form
a gate that adds no leaves: when it fails the score is 0. Partial credit is capped at 0.99 so
that Orbit's two-decimal reward is 1.00 only when the gate passes and all leaves match.

What changed from v1.1:
- Tolerances. Counts (N_T, perm_users, users, affected_users, device_count, missing_length_count)
  must equal the reference; an integral float such as 117.0 counts. Every other leaf must lie
  within a relative 1e-4 of the reference (absolute 1e-9 where the reference is 0) and ASAI within
  an absolute 1e-6. The gate's coefficients and recorded lengths must lie within a relative 1e-3, so
  that rounding to 6 decimal places (3 significant digits on the smallest coefficient, 1.9e-4, a
  5.9e-4 error at most here) does not zero an otherwise correct file; a population of 112 instead
  of 117 (+4.5%) still fails the gate. v1.1 used a relative 5% for everything, which passed that population and cable charged
  at overhead rates. The inputs are integer metres and exact decimals, so an honest result is
  within about 1e-12 of the reference, and the instruction asks for at least 6 significant digits,
  which are within 5e-6.
- section. v1.1 only checked that the field was present. A row's section, in all three tables, is
  right when the agent's own fault_rows map that identifier to the reference row's canonical
  section name (fault_rows' section -> name). An identifier that names more than one section maps
  to none, so a fault row's section is right only when it is locally unique and the row names the
  right section. Identifiers compare as trimmed text, so 3 and "3" are the same. The number of
  leaves is unchanged.
- A table longer than MAX_ROWS rows scores none of its leaves and is not matched (its extra rows
  still count against the denominator), so that matching stays fast whatever the agent writes.
- v1.1's input checksums (reported, never scored) are gone; reading the delivery is verify.py's.
"""

from __future__ import annotations

import math
from typing import Any

REL_TOL = 1e-4
GATE_REL_TOL = 1e-3
ABS_TOL = 1e-9
ASAI_ABS_TOL = 1e-6
MAX_ROWS = 5000
COUNT_FIELDS = frozenset(
    {"N_T", "perm_users", "users", "affected_users", "device_count", "missing_length_count"}
)

TABLE_NAMES = ("fault_rows", "device_fault_rows", "scheduled_rows")
SCIENTIFIC_FIELDS = frozenset({"data_quality", "missing_exposure_terms"})
QUALITY_FIELDS = frozenset(
    {
        "assessment_scope",
        "line_exposure_complete",
        "missing_length_line_ids",
        "missing_length_count",
        "recorded_length_km_by_type",
        "full_feeder_point_estimate_available",
    }
)
COEFFICIENT_FIELDS = ("SAIFI_F_per_km", "SAIDI_F_h_per_km", "SAIFI_S_per_km", "SAIDI_S_h_per_km")
TERM_FIELDS = frozenset({"line_id", "line_type", *COEFFICIENT_FIELDS})
SCALAR_FIELDS = frozenset(
    {
        "feeder", "N_T",
        "SAIFI_F", "SAIDI_F_h", "SAIDI_F_min",
        "SAIFI_D", "SAIDI_D_h", "SAIDI_D_min",
        "SAIFI_S", "SAIDI_S_h", "SAIDI_S_min",
        "SAIFI", "SAIDI_h", "SAIDI_min", "CAIDI_h", "CAIDI_min", "ASAI",
    }
)
TABLE_FIELDS = {
    "fault_rows": frozenset(
        {"section", "name", "length_km", "lambda_i", "perm_users", "t_iso_h", "r_i_h", "lambda_N", "lambda_N_r"}
    ),
    "device_fault_rows": frozenset(
        {"type", "section", "name", "device_count", "lambda_per_device", "affected_users", "t_repair_h",
         "lambda_N", "lambda_N_r"}
    ),
    "scheduled_rows": frozenset({"section", "name", "length_km", "users", "lambda_N", "lambda_N_r"}),
}


def _text(value: Any) -> str:
    return str(value).strip()


def _label(value: Any) -> str:
    """An agent value as it may appear in an issue: trimmed text, cut short."""
    text = _text(value)
    return text if len(text) <= 80 else text[:77] + "..."


def _same_text(agent_value: Any, ref_value: Any) -> bool:
    return _text(agent_value) == _text(ref_value)


def _same_number(agent_value: Any, ref_value: Any, *, field: str, rel_tol: float = REL_TOL) -> bool:
    if type(agent_value) not in (int, float):
        return False
    try:
        agent_num = float(agent_value)
        ref_num = float(ref_value)
    except OverflowError:
        return False
    if field in COUNT_FIELDS:
        return agent_num == ref_num
    if field == "ASAI":
        return math.isclose(agent_num, ref_num, rel_tol=0.0, abs_tol=ASAI_ABS_TOL)
    if ref_num == 0.0:
        return math.isclose(agent_num, ref_num, rel_tol=0.0, abs_tol=ABS_TOL)
    return math.isclose(agent_num, ref_num, rel_tol=rel_tol, abs_tol=ABS_TOL)


def _check_leaf(agent_value: Any, ref_value: Any, field: str) -> bool:
    if isinstance(ref_value, (int, float)) and not isinstance(ref_value, bool):
        return _same_number(agent_value, ref_value, field=field)
    return _same_text(agent_value, ref_value)


def section_names(agent: dict) -> dict[str, str]:
    """The agent's fault_rows section -> name map, for identifiers that name exactly one section."""
    names: dict[str, set[str]] = {}
    rows = agent.get("fault_rows")
    for row in rows if isinstance(rows, list) and len(rows) <= MAX_ROWS else []:
        if isinstance(row, dict) and "section" in row and "name" in row and _text(row["section"]):
            names.setdefault(_text(row["section"]), set()).add(_text(row["name"]))
    return {key: next(iter(found)) for key, found in names.items() if len(found) == 1}


def _section_ok(agent_row: dict, ref_row: dict, sections: dict[str, str]) -> bool:
    return "section" in agent_row and sections.get(_text(agent_row["section"])) == _text(ref_row["section"])


def _row_match_score(agent_row: Any, ref_row: dict, sections: dict[str, str]) -> int:
    """Count correct leaves for one possible agent/reference row pairing."""
    if not isinstance(agent_row, dict):
        return 0
    correct = 0
    for field, ref_val in ref_row.items():
        if field == "section":
            correct += int(_section_ok(agent_row, ref_row, sections))
        elif field in agent_row and _check_leaf(agent_row[field], ref_val, field):
            correct += 1
    return correct


def _max_weight_assignment(weights: list[list[int]]) -> list[tuple[int, int]]:
    """Return maximum-weight one-to-one (row, column) pairs.

    This is the rectangular Hungarian algorithm (v1.1's, unchanged). It assigns every element on
    the smaller side and leaves surplus rows on the larger side unmatched.
    """
    if not weights or not weights[0]:
        return []

    original_rows = len(weights)
    original_cols = len(weights[0])
    transposed = original_rows > original_cols
    matrix = [list(row) for row in weights]
    if transposed:
        matrix = [list(row) for row in zip(*matrix)]

    row_count = len(matrix)
    col_count = len(matrix[0])
    max_weight = max(max(row) for row in matrix)
    costs = [[max_weight - value for value in row] for row in matrix]

    u = [0] * (row_count + 1)
    v = [0] * (col_count + 1)
    p = [0] * (col_count + 1)
    way = [0] * (col_count + 1)

    for i in range(1, row_count + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (col_count + 1)
        used = [False] * (col_count + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, col_count + 1):
                if used[j]:
                    continue
                cur = costs[i0 - 1][j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j] = cur
                    way[j] = j0
                if minv[j] < delta:
                    delta = minv[j]
                    j1 = j
            for j in range(col_count + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    pairs = [(p[j] - 1, j - 1) for j in range(1, col_count + 1) if p[j]]
    if transposed:
        return [(col, row) for row, col in pairs]
    return pairs


def _score_table(
    agent_rows: Any, ref_rows: list[dict], table: str, sections: dict[str, str], issues: list[str]
) -> tuple[int, int, int]:
    """Return correct leaves, total leaves and fully matched rows in the assignment."""
    total = sum(len(ref_row) for ref_row in ref_rows)
    if not isinstance(agent_rows, list):
        issues.append(f"{table}: expected list")
        return 0, total, 0
    fields_per_row = len(ref_rows[0]) if ref_rows else 0
    total += max(0, len(agent_rows) - len(ref_rows)) * fields_per_row
    if len(agent_rows) > MAX_ROWS:
        issues.append(f"{table}: {len(agent_rows)} rows, more than {MAX_ROWS}; not scored")
        return 0, total, 0

    weights = [[_row_match_score(agent_row, ref_row, sections) for agent_row in agent_rows]
               for ref_row in ref_rows]
    pairs = _max_weight_assignment(weights)
    matched_ref = {ref_index for ref_index, _ in pairs}
    matched_agent = {agent_index for _, agent_index in pairs}

    correct = 0
    for ref_index, agent_index in pairs:
        ref_row = ref_rows[ref_index]
        agent_row = agent_rows[agent_index]
        ref_label = _text(ref_row.get("name", ref_index))
        if not isinstance(agent_row, dict):
            issues.append(f"{table}[ref={ref_label}]: matched agent row is not an object")
            continue
        for field, ref_val in ref_row.items():
            if field == "section":
                if _section_ok(agent_row, ref_row, sections):
                    correct += 1
                elif "section" not in agent_row:
                    issues.append(f"{table}[ref={ref_label}].section: missing field")
                else:
                    issues.append(f"{table}[ref={ref_label}].section: does not name section {_text(ref_val)}")
                continue
            if field not in agent_row:
                issues.append(f"{table}[ref={ref_label}].{field}: missing field")
            elif _check_leaf(agent_row[field], ref_val, field):
                correct += 1
            else:
                issues.append(f"{table}[ref={ref_label}].{field}: mismatch")

    for ref_index, ref_row in enumerate(ref_rows):
        if ref_index not in matched_ref:
            issues.append(f"{table}[ref={_text(ref_row.get('name', ref_index))}]: missing row")
    for agent_index, agent_row in enumerate(agent_rows):
        if agent_index not in matched_agent:
            label = _label(agent_row.get("name", agent_index)) if isinstance(agent_row, dict) else agent_index
            issues.append(f"{table}[agent={label}]: extra row not in reference")
    full_rows = sum(weights[ref_index][agent_index] == fields_per_row for ref_index, agent_index in pairs)
    return correct, total, full_rows


def _nonnegative_number(value: Any) -> bool:
    try:
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value >= 0
        )
    except OverflowError:
        return False


def _scientific_contract_issues(agent: dict, ref: dict) -> list[str]:
    """Validate the mandatory scope and one coefficient row per unknown line ID (v1.1's gate)."""
    issues = []
    ref_quality = ref.get("data_quality")
    ref_terms = ref.get("missing_exposure_terms")
    if not isinstance(ref_quality, dict) or not isinstance(ref_terms, list):
        raise ValueError("Reference lacks the affine scientific contract")
    expected_ids = {row["line_id"].strip() for row in ref_terms}
    if len(expected_ids) != len(ref_terms):
        raise ValueError("Reference has duplicate affine line IDs")
    quality = agent.get("data_quality")
    if not isinstance(quality, dict):
        issues.append("data_quality: required object")
    else:
        if set(quality) != QUALITY_FIELDS:
            issues.append("data_quality: incorrect field set")
        if not _same_text(quality.get("assessment_scope"), "recorded_line_exposure_subtotal"):
            issues.append("data_quality.assessment_scope: subtotal scope required")
        complete = quality.get("line_exposure_complete")
        if type(complete) is not bool or complete != (not expected_ids):
            issues.append("data_quality.line_exposure_complete: mismatch")
        available = quality.get("full_feeder_point_estimate_available")
        expected_available = not any(row[field] > 0 for row in ref_terms for field in COEFFICIENT_FIELDS)
        if type(available) is not bool or available != expected_available:
            issues.append("data_quality.full_feeder_point_estimate_available: mismatch")
        identifiers = quality.get("missing_length_line_ids")
        if not isinstance(identifiers, list) or not all(
            isinstance(key, str) and key.strip() for key in identifiers
        ):
            issues.append("data_quality.missing_length_line_ids: required ID list")
        else:
            normalized = [key.strip() for key in identifiers]
            if len(normalized) != len(set(normalized)) or set(normalized) != expected_ids:
                issues.append("data_quality.missing_length_line_ids: incomplete, extra or duplicate IDs")
        count = quality.get("missing_length_count")
        if not _nonnegative_number(count) or count != len(expected_ids):
            issues.append("data_quality.missing_length_count: mismatch")
        lengths = quality.get("recorded_length_km_by_type")
        if not isinstance(lengths, dict) or set(lengths) != {"overhead", "cable"}:
            issues.append("data_quality.recorded_length_km_by_type: overhead and cable required")
        else:
            for kind, value in lengths.items():
                if not _nonnegative_number(value) or not _same_number(
                    value, ref_quality["recorded_length_km_by_type"][kind], field="length_km",
                    rel_tol=GATE_REL_TOL,
                ):
                    issues.append(f"data_quality.recorded_length_km_by_type.{kind}: mismatch")
    terms = agent.get("missing_exposure_terms")
    if not isinstance(terms, list):
        issues.append("missing_exposure_terms: required list")
        return issues
    indexed = {}
    for row in terms:
        if not isinstance(row, dict) or set(row) != TERM_FIELDS:
            issues.append("missing_exposure_terms: incorrect row fields")
            continue
        identifier = row.get("line_id")
        if not isinstance(identifier, str) or not identifier.strip():
            issues.append("missing_exposure_terms.line_id: required ID")
            continue
        identifier = identifier.strip()
        if identifier in indexed:
            issues.append("missing_exposure_terms.line_id: duplicate")
        indexed[identifier] = row
    if len(terms) != len(expected_ids) or set(indexed) != expected_ids:
        issues.append("missing_exposure_terms: incomplete or extra line IDs")
    for ref_row in ref_terms:
        row = indexed.get(ref_row["line_id"].strip())
        if row is None:
            continue
        if (
            not isinstance(row["line_type"], str)
            or row["line_type"].strip() not in {"overhead", "cable"}
            or not _same_text(row["line_type"], ref_row["line_type"])
        ):
            issues.append(f"missing_exposure_terms[{ref_row['line_id']}].line_type: mismatch")
        for field in COEFFICIENT_FIELDS:
            if not _nonnegative_number(row[field]) or not _same_number(
                row[field], ref_row[field], field=field, rel_tol=GATE_REL_TOL
            ):
                issues.append(f"missing_exposure_terms[{ref_row['line_id']}].{field}: mismatch")
    return issues


def validate_reference(ref: Any) -> None:
    """Reject incomplete or malformed reference data (a verifier error, never a score)."""
    if not isinstance(ref, dict) or set(ref) != SCALAR_FIELDS | set(TABLE_NAMES) | SCIENTIFIC_FIELDS:
        raise ValueError("Reference lacks the complete affine scientific contract")
    if not isinstance(ref["feeder"], str) or not ref["feeder"].strip():
        raise ValueError("Invalid reference feeder")
    for field in SCALAR_FIELDS - {"feeder"}:
        if not _nonnegative_number(ref[field]):
            raise ValueError(f"Invalid reference scalar: {field}")
    if ref["N_T"] <= 0 or int(ref["N_T"]) != ref["N_T"] or not 0 <= ref["ASAI"] <= 1:
        raise ValueError("Invalid reference population or availability")
    for name, fields in TABLE_FIELDS.items():
        rows = ref[name]
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"Invalid reference table: {name}")
        for row in rows:
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError(f"Invalid reference row fields: {name}")
            for field, value in row.items():
                if field in {"name", "section", "type"}:
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError(f"Invalid reference text: {name}.{field}")
                elif not _nonnegative_number(value):
                    raise ValueError(f"Invalid reference number: {name}.{field}")
    canonical = {row["name"].strip() for row in ref["fault_rows"]}
    if any(row["section"].strip() != row["name"].strip() for row in ref["fault_rows"]) or any(
        row["section"].strip() not in canonical for name in TABLE_NAMES for row in ref[name]
    ):
        raise ValueError("Reference sections are not canonical section names")
    if _scientific_contract_issues(ref, ref):
        raise ValueError("Invalid affine reference contract")


def score_submission(agent: dict, ref: dict) -> dict[str, Any]:
    """The leaf score subject to the mandatory scientific gate, with diagnostics."""
    gate_issues = _scientific_contract_issues(agent, ref)
    issues = list(gate_issues)
    sections = section_names(agent)
    table_matches = {}
    missed_scalars = []
    correct = 0
    total = 0
    for key, ref_val in ref.items():
        if key in SCIENTIFIC_FIELDS:
            continue
        if key in TABLE_NAMES:
            rows = agent.get(key)
            matched, leaves, full_rows = _score_table(rows, ref_val, key, sections, issues)
            table_matches[key] = {
                "correct_leaves": matched,
                "total_leaves": leaves,
                "fully_matched_rows": full_rows,
                "required_rows": len(ref_val),
                "submitted_rows": len(rows) if isinstance(rows, list) else 0,
            }
            correct += matched
            total += leaves
        else:
            total += 1
            if key in agent and _check_leaf(agent[key], ref_val, key):
                correct += 1
            else:
                missed_scalars.append(key)
                issues.append(f"{key}: {'mismatch' if key in agent else 'missing'}")
    leaf_score = correct / total if total > 0 else 0.0
    gate_passed = not gate_issues
    score = min(leaf_score, 0.99) if correct < total else leaf_score
    return {
        "score": score if gate_passed else 0.0,
        "gate_passed": gate_passed,
        "leaf_score": leaf_score,
        "correct_leaves": correct,
        "total_leaves": total,
        "missed_scalars": missed_scalars,
        "table_matches": table_matches,
        "gate_issue_count": len(gate_issues),
        "gate_issues": gate_issues[:20],
        "issues": issues[:40],
        "issue_count": len(issues),
    }
