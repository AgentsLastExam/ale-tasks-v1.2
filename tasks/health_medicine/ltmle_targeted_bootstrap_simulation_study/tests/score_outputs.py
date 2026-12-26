"""Checks of the submitted (and rerun) CSV files: pure functions over bytes, no agent code.

v1.1's rules (scripts/verify_hidden_smoke.py and scripts/score_outputs.py at 2e91edd) are kept:
the exact raw and summary headers, plan metadata on every row (seed = base_seed + r - 1,
bootstrap_seed = base_seed + 5000 + r - 1, n, tau, B, folds, learners, effect, positivity,
never_treat / always_treat), one row per (method, scenario, replicate_id), the canonical truth
within 1e-6, finite values, SE >= 0, low <= high, Wald intervals at qnorm(.975) within 1e-7,
quantile ends inside [-1, 1], the full-data point shared by both bootstrap rows and the
bootstrap SE shared by Wald and quantile rows (1e-8), and summary.csv equal to the contract's
formulas over raw_results.csv after rounding to six decimals (1.1e-6).

Added: raw_results.csv is compared row by row, per (method, scenario, replicate_id), with the
evaluator's run of the same plan at v1.1's hidden-rerun tolerances (estimate and std_error
1e-5, conf_low and conf_high 1e-4). v1.1 did this only for the hidden plan, which reaches none
of the contract's boundary rules; the public plan reaches the epsilon-endpoint rule 230 times,
and the reference pipeline reproduces all 800 public rows at 1e-15 on this image.

A file that cannot be read as the contract's CSV (not UTF-8, NUL bytes, ragged rows, missing
or extra columns, other text mixed in) fails with a reason; nothing here raises on agent data.
A UTF-8 byte-order mark and CRLF line ends are accepted, and quoting is free.
"""

from __future__ import annotations

import csv
import io
import math
import re
import statistics
from typing import Any

RAW_COLUMNS = [
    "method", "scenario", "replicate_id", "seed", "bootstrap_seed", "n", "tau", "bootstrap_B",
    "folds", "learners_outcome", "learners_trt", "treatment_effect", "positivity_violation",
    "reference_policy", "target_policy", "estimate", "std_error", "conf_low", "conf_high",
    "tau_true",
]
SUMMARY_COLUMNS = ["method", "scenario", "bias", "empirical_se", "estimated_se", "se_ratio",
                   "coverage", "ci_width"]
METRICS = SUMMARY_COLUMNS[2:]
METHODS = [
    "Full-Data Targeting Contrast (EIF)",
    "Standard LMTP Contrast (EIF)",
    "Targeted Bootstrap (Quantile)",
    "Targeted Bootstrap (Wald)",
]
PLAN_COLUMNS = ["scenario", "n", "tau", "treatment_effect", "positivity_violation",
                "replications", "base_seed", "bootstrap_B", "folds", "learners_outcome",
                "learners_trt", "tau_true_seed"]
PLAN_INTEGERS = ("n", "tau", "replications", "base_seed", "bootstrap_B", "folds", "tau_true_seed")
RAW_TOLERANCES = {"estimate": 1e-5, "std_error": 1e-5, "conf_low": 1e-4, "conf_high": 1e-4}
SUMMARY_TOLERANCES = {"bias": 0.03, "empirical_se": 0.05, "estimated_se": 0.05,
                      "se_ratio": 0.2, "coverage": 0.12, "ci_width": 0.12}
DERIVATION_TOLERANCE = 1.1e-6
TRUTH_TOLERANCE = 1e-6
Z975 = statistics.NormalDist().inv_cdf(0.975)
MAX_EXAMPLES = 10


class Invalid(Exception):
    """The file is not the contract's CSV; the message says why."""


def _number(value: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return math.nan
    return number


def parse_csv(data: bytes, columns: list[str], what: str) -> list[dict[str, str]]:
    """Rows of a CSV whose header is exactly ``columns``; Invalid otherwise."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Invalid(f"{what} is not UTF-8 text ({exc.reason} at byte {exc.start})") from None
    if "\x00" in text:
        raise Invalid(f"{what} contains NUL bytes")
    try:
        records = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        raise Invalid(f"{what} is not valid CSV: {exc}") from None
    records = [record for record in records if record]  # blank lines, as csv.DictReader skips
    if not records:
        raise Invalid(f"{what} is empty")
    header = records[0]
    if header != columns:
        raise Invalid(f"{what} header is {header[:25]!r}, the contract's is {columns!r}")
    rows = []
    for number, record in enumerate(records[1:], start=2):
        if len(record) != len(columns):
            raise Invalid(f"{what} line {number} has {len(record)} fields, the header {len(columns)}")
        rows.append(dict(zip(columns, record)))
    if not rows:
        raise Invalid(f"{what} has a header and no rows")
    return rows


def load_plan(data: bytes) -> list[dict[str, Any]]:
    """The evaluator's own plan (trusted): integers parsed."""
    plan = []
    for row in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        plan.append({key: (int(row[key]) if key in PLAN_INTEGERS else row[key]) for key in PLAN_COLUMNS})
    return plan


def _replicate(value: str) -> int | None:
    number = _number(value)
    if not math.isfinite(number) or not number.is_integer():
        return None
    return int(number)


def validate_raw(rows: list[dict[str, str]], plan: list[dict[str, Any]],
                 truth: dict[str, float]) -> list[str]:
    """v1.1's _validate_raw_results and _scientific_raw_invariants; a list of problems."""
    problems: list[str] = []
    by_scenario = {row["scenario"]: row for row in plan}
    expected = {(method, row["scenario"], r) for row in plan
                for r in range(1, row["replications"] + 1) for method in METHODS}
    seen: set[tuple[str, str, int]] = set()
    for row in rows:
        key_text = f"({row['method']!r}, {row['scenario']!r}, {row['replicate_id']!r})"
        replicate = _replicate(row["replicate_id"])
        if replicate is None:
            problems.append(f"replicate_id {row['replicate_id']!r} is not an integer")
            continue
        key = (row["method"], row["scenario"], replicate)
        if key in seen:
            problems.append(f"duplicate row {key_text}")
            continue
        seen.add(key)
        if row["method"] not in METHODS:
            problems.append(f"unexpected method {row['method']!r}")
            continue
        plan_row = by_scenario.get(row["scenario"])
        if plan_row is None:
            problems.append(f"unexpected scenario {row['scenario']!r}")
            continue
        exact = {
            "seed": plan_row["base_seed"] + replicate - 1,
            "bootstrap_seed": plan_row["base_seed"] + 5000 + replicate - 1,
            "n": plan_row["n"], "tau": plan_row["tau"], "bootstrap_B": plan_row["bootstrap_B"],
            "folds": plan_row["folds"], "learners_outcome": plan_row["learners_outcome"],
            "learners_trt": plan_row["learners_trt"],
            "treatment_effect": plan_row["treatment_effect"],
            "positivity_violation": plan_row["positivity_violation"],
            "reference_policy": "never_treat", "target_policy": "always_treat",
        }
        for name, value in exact.items():
            ok = _number(row[name]) == value if isinstance(value, int) else row[name] == value
            if not ok:
                problems.append(f"{key_text}: {name} is {row[name]!r}, the plan gives {value!r}")
        observed_truth = _number(row["tau_true"])
        if not (math.isfinite(observed_truth) and abs(observed_truth - truth[row["scenario"]]) <= TRUTH_TOLERANCE):
            problems.append(f"{key_text}: tau_true is {row['tau_true']!r}, the canonical truth "
                            f"{truth[row['scenario']]!r}")
        for name in ("estimate", "std_error", "conf_low", "conf_high"):
            if not math.isfinite(_number(row[name])):
                problems.append(f"{key_text}: {name} {row[name]!r} is not a finite number")
    missing, extra = expected - seen, seen - expected
    if missing or extra:
        problems.append(f"rows do not cover the plan: {len(missing)} missing (e.g. {sorted(missing)[:3]}), "
                        f"{len(extra)} unexpected (e.g. {sorted(extra)[:3]})")
    if problems:
        return problems
    grouped: dict[tuple[str, int], dict[str, dict[str, str]]] = {}
    for row in rows:
        key = (row["scenario"], _replicate(row["replicate_id"]))
        grouped.setdefault(key, {})[row["method"]] = row
        estimate, error, low, high = (_number(row[name]) for name in ("estimate", "std_error", "conf_low", "conf_high"))
        where = f"({row['method']!r}, {key[0]!r}, {key[1]})"
        if error < 0 or low > high or abs(estimate) > 1 + 1e-8:
            problems.append(f"{where}: estimate, SE or interval out of range")
        if row["method"] != "Targeted Bootstrap (Quantile)":
            if max(abs(low - (estimate - Z975 * error)), abs(high - (estimate + Z975 * error))) > 1e-7:
                problems.append(f"{where}: not a Wald interval estimate +- qnorm(.975) * SE")
        elif low < -1 - 1e-8 or high > 1 + 1e-8:
            problems.append(f"{where}: quantile interval outside [-1, 1]")
    for (scenario, replicate), methods in grouped.items():
        full = _number(methods["Full-Data Targeting Contrast (EIF)"]["estimate"])
        wald, quantile = methods["Targeted Bootstrap (Wald)"], methods["Targeted Bootstrap (Quantile)"]
        if max(abs(full - _number(wald["estimate"])), abs(full - _number(quantile["estimate"]))) > 1e-8:
            problems.append(f"({scenario!r}, {replicate}): bootstrap rows do not share the full-data point")
        if abs(_number(wald["std_error"]) - _number(quantile["std_error"])) > 1e-8:
            problems.append(f"({scenario!r}, {replicate}): Wald and quantile rows do not share the bootstrap SE")
    return problems


def compare_raw(rows: list[dict[str, str]], reference: list[dict[str, str]]) -> dict[str, Any]:
    """Row-by-row comparison with the evaluator's run (rows already validated against the plan,
    so the keys match). Returns the mismatch count, the largest differences and examples."""
    def keyed(items):
        return {(row["method"], row["scenario"], _replicate(row["replicate_id"])): row for row in items}
    mine, theirs = keyed(rows), keyed(reference)
    mismatches, worst, examples = 0, {name: 0.0 for name in RAW_TOLERANCES}, []
    for key in sorted(theirs):
        for name, tolerance in RAW_TOLERANCES.items():
            difference = abs(_number(mine[key][name]) - _number(theirs[key][name]))
            worst[name] = max(worst[name], difference)
            if not difference <= tolerance:
                mismatches += 1
                if len(examples) < MAX_EXAMPLES:
                    examples.append(f"{key}: {name} {mine[key][name]} vs {theirs[key][name]} "
                                    f"(|diff| {difference:.3g} > {tolerance:g})")
    return {"mismatches": mismatches, "rows": len(theirs),
            "max_abs_diff": {name: float(f"{value:.6g}") for name, value in worst.items()},
            "examples": examples}


def derive_summary(rows: list[dict[str, str]], plan: list[dict[str, Any]]) -> list[dict[str, str]]:
    """v1.1's _recompute_summary_rows: the contract's formulas, rounded to six decimals."""
    keyed: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in rows:
        keyed.setdefault((row["method"], row["scenario"]), []).append(row)
    summary = []
    for plan_row in plan:
        for method in METHODS:
            items = keyed[(method, plan_row["scenario"])]
            estimate = [_number(row["estimate"]) for row in items]
            error = [_number(row["std_error"]) for row in items]
            low = [_number(row["conf_low"]) for row in items]
            high = [_number(row["conf_high"]) for row in items]
            truth = _number(items[0]["tau_true"])
            empirical = statistics.stdev(estimate) if len(estimate) > 1 else 0.0
            estimated = statistics.fmean(error)
            values = {
                "bias": statistics.fmean(value - truth for value in estimate),
                "empirical_se": empirical,
                "estimated_se": estimated,
                "se_ratio": estimated / empirical if empirical > 0 else 0.0,
                "coverage": statistics.fmean(1.0 if low[i] <= truth <= high[i] else 0.0 for i in range(len(items))),
                "ci_width": statistics.fmean(high[i] - low[i] for i in range(len(items))),
            }
            summary.append({"method": method, "scenario": plan_row["scenario"],
                            **{name: f"{round(value, 6):.6f}" for name, value in values.items()}})
    return summary


def compare_summary(rows: list[dict[str, str]], reference: list[dict[str, str]],
                    tolerances: dict[str, float], what: str) -> list[str]:
    """Rows matched by (method, scenario), every metric within its tolerance."""
    def keyed(items):
        table: dict[tuple[str, str], dict[str, str]] = {}
        for row in items:
            key = (row["method"], row["scenario"])
            if key in table:
                raise Invalid(f"{what}: duplicate row {key}")
            table[key] = row
        return table
    try:
        mine, theirs = keyed(rows), keyed(reference)
    except Invalid as exc:
        return [str(exc)]
    if set(mine) != set(theirs):
        return [f"{what}: rows {sorted(set(mine) ^ set(theirs))[:4]} differ from the plan's method x scenario rows"]
    problems = []
    for key in sorted(theirs):
        for name, tolerance in tolerances.items():
            mine_value, their_value = _number(mine[key][name]), _number(theirs[key][name])
            if not (math.isfinite(mine_value) and abs(mine_value - their_value) <= tolerance):
                problems.append(f"{what}: {key} {name} is {mine[key][name]!r}, expected "
                                f"{theirs[key][name]} within {tolerance:g}")
    return problems


def check_summary(summary_rows: list[dict[str, str]], raw_rows: list[dict[str, str]],
                  plan: list[dict[str, Any]], expected: list[dict[str, str]], what: str) -> list[str]:
    """summary.csv derived from raw_results.csv (1.1e-6) and, as in v1.1, near the evaluator's
    summary of that plan (v1.1's metric tolerances)."""
    derived = derive_summary(raw_rows, plan)
    problems = compare_summary(summary_rows, derived, {name: DERIVATION_TOLERANCE for name in METRICS},
                               f"{what} vs the summary of raw_results.csv")
    return problems or compare_summary(summary_rows, expected, SUMMARY_TOLERANCES,
                                       f"{what} vs the evaluator's summary")


def check_groups(description: bytes, plan: list[dict[str, Any]], summary: list[dict[str, str]]) -> str | None:
    """Check the actual grouped rows against a summary recomputed from the rerun."""
    size_of = {row["scenario"]: row["n"] for row in plan}
    expected = {(size_of[row["scenario"]], row["method"], row["scenario"]): row for row in summary}
    sizes = set(size_of.values())
    remaining = set(expected)
    seen_sizes = set()
    try:
        records = csv.reader(io.StringIO(description.decode("utf-8")), delimiter="\t", strict=True)
        kind, length = next(records)
        if kind not in ("list", "data.frame"):
            return "expected a list or data frame"
        if int(length) != (len(sizes) if kind == "list" else 1):
            return "wrong number of groups"
        for index in range(int(length)):
            label, attribute, count = next(records)
            columns = [name.lower() for name in next(records)]
            if int(count) < 1 or "method" not in columns:
                return f"element {index + 1} has no method rows"
            if len(set(columns)) != len(columns):
                return f"element {index + 1} has ambiguous columns"
            metrics = {name: re.sub(r"^(?:mean|avg)_|_(?:mean|avg)$", "", name) for name in columns}
            metrics = {name: metric for name, metric in metrics.items() if metric in METRICS}
            if not metrics:
                return f"element {index + 1} has no summary metrics"
            size_columns = set(columns) & {"n", "sample_size"}
            group_sizes = set()
            hints = []
            if kind == "list":
                integers = re.findall(r"\d+", label)
                if len(integers) == 1 and (not size_columns or _number(integers[0]) in sizes or re.fullmatch(
                        r"(?:(?:n|sample_size)[ =:_-]*)?\d+", label.strip().lower())):
                    hints.append(_number(integers[0]))
                if attribute:
                    hints.append(_number(attribute))
            for _ in range(int(count)):
                values = next(records)
                if len(values) != len(columns):
                    return "incomplete grouped row"
                row = dict(zip(columns, values))
                candidates = set(hints + [_number(row[name]) for name in size_columns])
                if len(candidates) != 1 or not candidates <= sizes:
                    return f"element {index + 1} has missing, inconsistent or unknown sample size"
                size = candidates.pop()
                group_sizes.add(size)
                method = row["method"]
                keys = ({(size, method, row["scenario"])} if "scenario" in row else
                        {key for key in expected if key[:2] == (size, method)})
                if not keys or not keys <= remaining:
                    return f"unexpected or repeated group membership: {size:g}, {method}, {row.get('scenario')}"
                remaining.difference_update(keys)
                for name, metric in metrics.items():
                    target = statistics.fmean(float(expected[key][metric]) for key in keys)
                    if not abs(_number(row[name]) - target) <= DERIVATION_TOLERANCE:
                        return f"n={size:g}, {method}: grouped {name} does not match the verified results"
            if kind == "list" and (len(group_sizes) != 1 or group_sizes & seen_sizes):
                return "each list element must contain a different single sample size"
            seen_sizes.update(group_sizes)
        if next(records, None) is not None:
            return "unexpected extra grouped rows"
    except (ValueError, StopIteration, csv.Error):
        return "invalid grouped result description"
    if remaining:
        return f"grouped results omit {len(remaining)} method/scenario rows, including {min(remaining)}"
    return None
