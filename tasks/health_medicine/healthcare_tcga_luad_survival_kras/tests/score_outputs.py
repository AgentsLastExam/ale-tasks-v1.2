"""Scorer for healthcare_tcga_luad_survival_kras (v1.1's scripts/score_outputs.py, rebuilt).

The data are a frozen GDC Data Release 46 snapshot and the instruction determines the cohort (the
conventions an analyst cannot choose alone are stated, the rest is described as outcomes), so the
answer is unique: the 486-patient reference cohort (assets/reference_cohort.csv, v1.1's,
re-derived exactly from the snapshot) and the statistics R's survival package computes from it
(assets/expected_stats.json, written by make_expected.R). v1.1 compared only patient-set F1,
recomputed the statistics from the agent's own rows and capped failed gates at 0.84, so invented
clinical values, dropped or invented patients and invented proportional-hazards values all
scored 0.84 to 1.0.

Gates; any failure scores 0:
- cohort.csv: UTF-8 CSV (a byte-order mark is accepted) with the instructed columns (extra
  columns, R's row-name column and quoting are accepted), one row per patient, every required
  value present and in range (v1.1's rules). The patient set equals the reference; per patient
  the file_id is the reference's, the sample_id is its 16-character sample submitter_id (or the
  first 15 characters, as v1.1 accepted), kras_expression_selected is within 1e-4 of the
  tpm_unstranded value, time_days and status are exact, age_at_diagnosis_years is within 0.01
  year, stage_group is equal, raw_stage is equal ignoring case, spaces and a leading "Stage",
  and kras_group is the reference's.
- cox_results.json: a JSON object. cohort_summary's four counts are exact and the median is
  within 0.01% (relative, as v1.1). log_rank's chi-squared is within 0.1% and its p within 1%
  (relative). cox_model holds, for KRAS-high, age and advanced stage, the hazard ratio and both
  95% limits within 0.1% and the Wald p within 1%. ph_test holds, for the same three terms, the
  chi-squared and p of cox.zph (survival 3.8, transform "km") within 1%. Cox and cox.zph values may match R's Efron
  fit (its default) or its Breslow fit: the two differ by 1e-4 to 5e-3 relative.
- km_plot.png: a valid, non-trivial PNG; verify.py also checks the rendered KM curves
  against landmarks calculated from this stage's reference.

Layouts are free where v1.1's contract left them free (F1, F14): a term's entry may sit at any
depth of its section, as a dict keyed by the term, a dict or row carrying the name in a field
such as variable, term or _row (jsonlite's data-frame rows), columns of parallel arrays, or
statistic/p dicts keyed by term; any key containing kras, stage or age names the term (stage is
tested before age), GLOBAL rows are not terms, length-1 arrays count as their element and
numeric strings as numbers. Every synonym and repeated entry must match, and at least
one entry per term must be complete. Cox and PH must match a common fit.

When every gate passes, what is left keeps v1.1's weights: 0.875 for the gated work (artifacts
15%, cohort 25%, derivations 25%, statistics 20%, PNG 2.5%), 0.05 when analysis.R is valid R
syntax (v1.1's artifact item), and 0.0375 each for the verifier's rerun of analysis.R on an
altered copy of the GDC snapshot (v1.1's 7.5% for the workflow, which it judged by keywords):
one half when the regenerated cohort.csv is the altered snapshot's cohort, the other when the
regenerated cox_results.json holds its statistics and a valid km_plot.png is regenerated, both
by the gates above (review R3, R5).
"""

from __future__ import annotations

import binascii
import csv
import io
import json
import math
import re
import struct
import zlib
from dataclasses import dataclass, field
from itertools import groupby
from typing import Any

REQUIRED_COLUMNS = [
    "patient_id", "sample_id", "file_id", "kras_expression_selected", "kras_group", "time_days",
    "status", "age_at_diagnosis_years", "raw_stage", "stage_group",
]
TERMS = ("kras_group_high", "age_at_diagnosis_years", "stage_group_advanced")
SUMMARY_COUNTS = ("n_patients", "n_events", "n_kras_high", "n_kras_low")
TIES = ("efron", "breslow")

EXPRESSION_ATOL = 1e-4
TIME_ATOL = 1e-6
AGE_ATOL = 0.01
MEDIAN_RTOL = 1e-4   # the median TPM (v1.1: rtol 1e-4 as well)
RTOL_STAT = 1e-3   # log-rank chi-squared, hazard ratios and their 95% limits
RTOL_P = 1e-2      # every p-value, and cox.zph's chi-squared
FLOAT_EPS = 1e-12   # float noise allowed on top of every tolerance

W_GATED = 0.875
W_SYNTAX = 0.05
W_RERUN_COHORT = 0.0375
W_RERUN_RESULTS = 0.0375
MAX_DEPTH = 12
MAX_EXAMPLES = 5


class InvalidOutput(ValueError):
    """An output that cannot be scored: a failed gate, never a verifier error."""


# -- small value helpers --------------------------------------------------------------------------

def _unwrap(value: Any) -> Any:
    while isinstance(value, list) and len(value) == 1:
        value = value[0]
    return value


def number(value: Any) -> float | None:
    """A finite float from a JSON or CSV value (length-1 arrays unwrapped, numeric strings read)."""
    value = _unwrap(value)
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _key(name: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def term_of(name: Any) -> str | None:
    """The model term a name stands for; GLOBAL and anything else is None."""
    text = re.sub(r"[^a-z0-9]+", "_", str(name).lower())
    if "global" in text:
        return None
    if "kras" in text:
        return "kras_group_high"
    if "stage" in text:
        return "stage_group_advanced"
    if "age" in text:
        return "age_at_diagnosis_years"
    return None


def _close(observed: float | None, expected: float, *, rtol: float = 0.0, atol: float = 0.0) -> bool:
    slack = atol + rtol * abs(expected) + FLOAT_EPS * max(1.0, abs(expected))
    return observed is not None and abs(observed - expected) <= slack


def _normal_stage(raw: str) -> str:
    text = re.sub(r"\s+", "", raw.upper())
    return re.sub(r"^STAGE", "", text)


def shown(value: Any) -> Any:
    """A value the JSON result can hold: non-finite floats become strings."""
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    if isinstance(value, dict):
        return {str(k): shown(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [shown(v) for v in value]
    return value


# -- cohort.csv -------------------------------------------------------------------------------------

@dataclass
class Row:
    patient_id: str
    sample_id: str
    file_id: str
    expression: float
    group: str
    time_days: float
    status: int
    age: float
    raw_stage: str
    stage_group: str


def parse_cohort(payload: bytes) -> dict[str, Row]:
    """v1.1's cohort.csv rules; raises InvalidOutput with the reason."""
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidOutput("cohort.csv is not UTF-8") from exc
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        fields = reader.fieldnames or []
        raw_rows = list(reader)
    except (csv.Error, ValueError) as exc:
        raise InvalidOutput(f"cohort.csv is not valid CSV: {exc}") from exc
    if len(fields) != len(set(fields)):
        raise InvalidOutput("cohort.csv has duplicate column names")
    missing = [name for name in REQUIRED_COLUMNS if name not in fields]
    if missing:
        raise InvalidOutput(f"cohort.csv lacks the columns {missing}")
    if not raw_rows:
        raise InvalidOutput("cohort.csv has no rows")
    rows: dict[str, Row] = {}
    for line, raw in enumerate(raw_rows, start=2):
        if None in raw or any(value is None for value in raw.values()):
            raise InvalidOutput(f"cohort.csv line {line} has a different number of fields than the header")
        patient = raw["patient_id"].strip()
        sample = raw["sample_id"].strip()
        file_id = raw["file_id"].strip()
        expression = number(raw["kras_expression_selected"])
        time_days = number(raw["time_days"])
        status = number(raw["status"])
        age = number(raw["age_at_diagnosis_years"])
        group = raw["kras_group"].strip().lower()
        stage_group = raw["stage_group"].strip().lower()
        if not patient or not sample or not file_id:
            raise InvalidOutput(f"cohort.csv line {line} has an empty patient_id, sample_id or file_id")
        if expression is None or expression < 0:
            raise InvalidOutput(f"cohort.csv line {line} has an invalid kras_expression_selected")
        if time_days is None or time_days < 0:
            raise InvalidOutput(f"cohort.csv line {line} has an invalid time_days")
        if status not in (0.0, 1.0):
            raise InvalidOutput(f"cohort.csv line {line} has an invalid status")
        if age is None or not 0 < age <= 130:
            raise InvalidOutput(f"cohort.csv line {line} has an invalid age_at_diagnosis_years")
        if group not in ("high", "low"):
            raise InvalidOutput(f"cohort.csv line {line} has an invalid kras_group")
        if stage_group not in ("early", "advanced"):
            raise InvalidOutput(f"cohort.csv line {line} has an invalid stage_group")
        if patient in rows:
            raise InvalidOutput(f"cohort.csv has patient {patient} more than once")
        rows[patient] = Row(patient, sample, file_id, expression, group, time_days, int(status), age,
                            raw["raw_stage"].strip(), stage_group)
    return rows


def _sample_matches(submitted: str, reference: str) -> bool:
    if len(submitted) >= 16:
        return submitted == reference
    return len(submitted) == 15 and submitted == reference[:15]


def compare_cohort(rows: dict[str, Row], reference: dict[str, Row]) -> list[str]:
    """Every difference from the reference cohort, as messages (empty when it is the same)."""
    problems: list[str] = []
    extra = sorted(set(rows) - set(reference))
    absent = sorted(set(reference) - set(rows))
    if extra or absent:
        problems.append(f"patient set differs from the reference ({len(reference)} patients): "
                        f"{len(absent)} missing {absent[:MAX_EXAMPLES]}, {len(extra)} not in it {extra[:MAX_EXAMPLES]}")
    checks = {
        "file_id": lambda a, b: a.file_id == b.file_id,
        "sample_id": lambda a, b: _sample_matches(a.sample_id, b.sample_id),
        "kras_expression_selected": lambda a, b: _close(a.expression, b.expression, atol=EXPRESSION_ATOL),
        "time_days": lambda a, b: _close(a.time_days, b.time_days, atol=TIME_ATOL),
        "status": lambda a, b: a.status == b.status,
        "age_at_diagnosis_years": lambda a, b: _close(a.age, b.age, atol=AGE_ATOL),
        "stage_group": lambda a, b: a.stage_group == b.stage_group,
        "raw_stage": lambda a, b: _normal_stage(a.raw_stage) == _normal_stage(b.raw_stage),
        "kras_group": lambda a, b: a.group == b.group,
    }
    common = sorted(set(rows) & set(reference))
    for name, same in checks.items():
        wrong = [patient for patient in common if not same(rows[patient], reference[patient])]
        if wrong:
            examples = [(p, shown(getattr(rows[p], _ATTR[name])), shown(getattr(reference[p], _ATTR[name])))
                        for p in wrong[:MAX_EXAMPLES]]
            problems.append(f"{name} differs from the reference for {len(wrong)} patients "
                            f"(patient, submitted, expected): {examples}")
    return problems


_ATTR = {"file_id": "file_id", "sample_id": "sample_id", "kras_expression_selected": "expression",
         "time_days": "time_days", "status": "status", "age_at_diagnosis_years": "age",
         "stage_group": "stage_group", "raw_stage": "raw_stage", "kras_group": "group"}


def load_reference(payload: bytes, patients: int) -> dict[str, Row]:
    rows = parse_cohort(payload)
    if len(rows) != patients:
        raise RuntimeError(f"a reference cohort has {len(rows)} patients, not {patients}")
    return rows


# -- cox_results.json -------------------------------------------------------------------------------

NAME_KEYS = {"variable", "term", "name", "covariate", "var", "row", "rowname", "rownames", "predictor",
             "coefficient", "coefname", "label", "parameter", "feature", "factor", "covariatename",
             "termname", "variablename", "modelterm", "rn"}
TERM_LABEL = re.compile(r"kras(?:group)?(?:high)?|age(?:atdiagnosis)?(?:years)?|stage(?:group)?(?:advanced|adv)?|global")


def _kind(key: Any) -> str | None:
    """The kind of value a key holds inside a term's entry: p, hr, lower, upper, stat or ci."""
    k = _key(key)
    if re.search(r"exp\s*\(\s*-", str(key).lower()):   # R's exp(-coef), 1 / HR
        return None
    if (k.startswith(("loghr", "loghazardratio", "adjustedp", "adjp"))
            or re.match(r"(?:coef|beta)(?:ci|lower|upper)", k)
            or k.endswith(("df", "adjusted", "method", "name", "label"))):
        return None
    if (k in ("p", "pv", "pr", "prz", "prgtz", "prchi", "prchisq", "prgtchisq", "pz", "pchisq")
            or k.startswith("pval") or k.endswith("pvalue") or k.endswith("pval")
            or re.search(r"(^|[^a-z0-9])p$", str(key).lower())):
        return "p"
    if k in ("hr", "hazardratio", "hazardratios", "expcoef", "expb", "expbeta", "hazard", "exponentiatedcoef"):
        return "hr"
    if "lower" in k or k.endswith("low") or k in ("lcl", "lci", "lo", "cil", "hrlo", "cilo"):
        return "lower"
    if "upper" in k or k.endswith("high") or k in ("ucl", "uci", "hi", "up", "ciu", "hrhi", "cihi"):
        return "upper"
    if (k.startswith("chi") or k.endswith("chisq") or k.endswith("chisquare") or k.endswith("chi2")
            or "statistic" in k or k in ("stat", "x2", "teststat", "lrstat", "score")):
        return "stat"
    if k.startswith("ci") or k.endswith("ci") or "confint" in k or "confidence" in k or k in ("conf", "interval"):
        return "ci"
    return None


def _values(entry: dict, kind: str) -> list[float]:
    """Every number under a key of ``kind`` in ``entry``; a 2-element interval gives lower/upper."""
    found: list[float] = []
    for key, raw in entry.items():
        k = _kind(key)
        if k == kind:
            value = number(raw)
            found.append(math.nan if value is None else value)
        elif k == "ci" and kind in ("lower", "upper"):
            pair = raw if isinstance(raw, list) else None
            if isinstance(raw, dict):
                for sub_key, sub in raw.items():
                    if _kind(sub_key) == kind:
                        value = number(sub)
                        found.append(math.nan if value is None else value)
            if pair is not None and len(pair) == 2:
                bounds = [number(item) for item in pair]
                found.append(math.nan if None in bounds else (min(bounds) if kind == "lower" else max(bounds)))
    return found


def _own_name(node: dict) -> tuple[bool, str | None]:
    """Recognize a model label in any column, not a substring of free text."""
    names = set()
    reports_values = any(_kind(key) and not isinstance(_unwrap(raw), (dict, list)) for key, raw in node.items())
    for key, raw in node.items():
        value = _unwrap(raw)
        if not isinstance(value, str):
            continue
        if _key(key) in NAME_KEYS or (reports_values and TERM_LABEL.fullmatch(_key(value))):
            term = term_of(value)
            if term or _key(value) == "global":
                names.add(term)
    if len(names) > 1:
        raise InvalidOutput("cox_results.json has conflicting term labels in one row")
    return bool(names), next(iter(names), None)


def _columnar(node: dict) -> list[tuple[str, dict]]:
    """Rows of a column layout: a list of names plus parallel lists of numbers."""
    rows: list[tuple[str, dict]] = []
    lengths = {len(values) for values in node.values() if isinstance(values, list) and len(values) >= 2
               and all(isinstance(item, str) for item in values)}
    for length in lengths:
        columns = {key: values for key, values in node.items() if isinstance(values, list) and len(values) == length}
        for index in range(length):
            row = {key: values[index] for key, values in columns.items()}
            _, term = _own_name(row)
            if term:
                rows.append((term, row))
    return rows


def _transposed(node: dict) -> list[tuple[str, dict]]:
    """Rows of a layout keyed by kind first: {"chisq": {"kras_group": ..}, "p": {"kras_group": ..}}."""
    by_term: dict[str, dict] = {}
    repeated = []
    for key, raw in node.items():
        if _kind(key) is None or not isinstance(raw, dict):
            continue
        for name, value in raw.items():
            term = term_of(name)
            if term:
                row = by_term.setdefault(term, {})
                if key in row:
                    repeated.append((term, {key: value}))
                else:
                    row[key] = value
    return list(by_term.items()) + repeated


def term_entries(node: Any, context: str | None = None, depth: int = 0) -> list[tuple[str, dict]]:
    """(term, entry) for every dict below ``node`` that can describe a term; the term comes from
    the entry's own name field, else from the nearest enclosing key that names a term."""
    found: list[tuple[str, dict]] = []
    if depth > MAX_DEPTH:
        return found
    if isinstance(node, dict):
        has_name, own = _own_name(node)
        if has_name and context and own != context:
            raise InvalidOutput(f"cox_results.json: row label conflicts with enclosing term {context}")
        term = own if has_name else context
        if term:
            found.append((term, node))
        found.extend(_columnar(node))
        found.extend(_transposed(node))
        for key, child in node.items():
            child_term = term_of(key)
            if child_term is None and "global" in str(key).lower():
                child_context = None
            else:
                child_context = child_term or term
            found.extend(term_entries(child, child_context, depth + 1))
    elif isinstance(node, list):
        for item in node:
            found.extend(term_entries(item, context, depth + 1))
    return found


def all_dicts(node: Any, depth: int = 0) -> list[dict]:
    if depth > MAX_DEPTH:
        return []
    if isinstance(node, dict):
        return [node] + [d for child in node.values() for d in all_dicts(child, depth + 1)]
    if isinstance(node, list):
        return [d for item in node for d in all_dicts(item, depth + 1)]
    return []


KINDS = {"cox": ("hr", "lower", "upper", "p"), "log_rank": ("stat", "p"), "ph": ("stat", "p")}


def entry_values(entry: dict, block: str) -> dict[str, list[float]]:
    return {kind: values for kind in KINDS[block] if (values := _values(entry, kind))}


@dataclass
class Targets:
    """The values cox_results.json must hold."""
    counts: dict[str, int]
    median: float
    log_rank: dict[str, float]                       # stat, p
    cox: dict[str, dict[str, dict[str, float]]]      # ties -> term -> hr, lower, upper, p
    ph: dict[str, dict[str, dict[str, float]]]       # ties -> term -> stat, p


def load_targets(expected: dict) -> Targets:
    cox = {ties: {term: {"hr": v["hazard_ratio"], "lower": v["ci_lower_95"], "upper": v["ci_upper_95"],
                         "p": v["p_value"]} for term, v in expected["cox"][ties].items()} for ties in TIES}
    ph = {ties: {term: {"stat": v["test_statistic"], "p": v["p_value"]}
                 for term, v in expected["ph_test"][ties].items()} for ties in TIES}
    summary = expected["cohort_summary"]
    targets = Targets(counts={k: int(summary[k]) for k in SUMMARY_COUNTS},
                      median=float(summary["median_kras_expression"]),
                      log_rank={"stat": expected["log_rank"]["test_statistic"], "p": expected["log_rank"]["p_value"]},
                      cox=cox, ph=ph)
    for block in (cox, ph):
        for ties in TIES:
            if set(block[ties]) != set(TERMS):
                raise RuntimeError(f"expected statistics lack terms for {ties}")
    return targets


@dataclass
class ResultsCheck:
    problems: list[str] = field(default_factory=list)
    ties: dict[str, str] = field(default_factory=dict)
    compatible_ties: list[str] = field(default_factory=list)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key[:80]!r}")
        result[key] = value
    return result


def parse_results(payload: bytes) -> dict:
    try:
        text = payload.decode("utf-8-sig")
        data = json.loads(text, object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise InvalidOutput(f"cox_results.json is not valid JSON: {str(exc)[:200]}") from exc
    if not isinstance(data, dict):
        raise InvalidOutput("cox_results.json is not a JSON object")
    return data


def _matches(values: dict[str, list[float]], want: dict[str, float], tolerances: dict[str, float]) -> bool:
    return all(_close(v, want[kind], rtol=tolerances[kind]) for kind, vs in values.items() for v in vs)


def _check_entries(entries: list[dict[str, list[float]]], want: dict[str, float], tolerances: dict[str, float]
                   ) -> str | None:
    """Why the entries of one term (or of the log-rank test) fail, or None: at least one entry must
    report every kind, and every value of every entry must match."""
    entries = [values for values in entries if values]
    if not any(set(want) <= set(values) for values in entries):
        return "no entry reports " + " and ".join(want)
    wrong = [{kind: [shown(v) for v in vs] for kind, vs in values.items()}
             for values in entries if not _matches(values, want, tolerances)]
    if wrong:
        return f"reported {wrong[:3]}"
    return None


def check_results(data: dict, targets: Targets) -> ResultsCheck:
    """Gate checks of cox_results.json against ``targets``."""
    check = ResultsCheck()
    sections = {name: data.get(name) for name in ("cohort_summary", "log_rank", "cox_model", "ph_test")}
    absent = [name for name, value in sections.items() if not isinstance(value, (dict, list))]
    if absent:
        check.problems.append(f"cox_results.json lacks the sections {absent}")

    summary = sections["cohort_summary"] if isinstance(sections["cohort_summary"], dict) else {}
    for name, want in targets.counts.items():
        got = number(summary.get(name))
        if got != want:
            check.problems.append(f"cohort_summary.{name} is {shown(_unwrap(summary.get(name)))!r}, expected {want}")
    median = number(summary.get("median_kras_expression"))
    if not _close(median, targets.median, rtol=MEDIAN_RTOL):
        check.problems.append(f"cohort_summary.median_kras_expression is {shown(median)!r}, expected {targets.median}")

    entries = [entry_values(entry, "log_rank") for entry in all_dicts(sections["log_rank"])]
    why = _check_entries(entries, targets.log_rank, {"stat": RTOL_STAT, "p": RTOL_P})
    if why:
        check.problems.append(f"log_rank: {why}; expected chi-squared {targets.log_rank['stat']:.6g} "
                              f"(within 0.1%) and p {targets.log_rank['p']:.6g} (within 1%)")

    matching = {}
    for block, section, tolerances in (
            ("cox", sections["cox_model"], {"hr": RTOL_STAT, "lower": RTOL_STAT, "upper": RTOL_STAT, "p": RTOL_P}),
            ("ph", sections["ph_test"], {"stat": RTOL_P, "p": RTOL_P})):
        by_term: dict[str, list[dict[str, list[float]]]] = {}
        try:
            terms = term_entries(section)
        except InvalidOutput as exc:
            check.problems.append(f"{block}: {exc}")
            continue
        for term, entry in terms:
            by_term.setdefault(term, []).append(entry_values(entry, block))
        attempts = []
        for ties, want in getattr(targets, block).items():
            failures = {term: why for term in TERMS
                        if (why := _check_entries(by_term.get(term, []), want[term], tolerances))}
            attempts.append((len(failures), ties, failures, want))
        _, ties, failures, want = min(attempts, key=lambda attempt: attempt[0])
        if failures:
            name = "cox_model" if block == "cox" else "ph_test"
            for term, why in failures.items():
                expected = {kind: float(f"{value:.6g}") for kind, value in want[term].items()}
                check.problems.append(f"{name} {term}: {why}; expected ({ties} ties) {expected}")
        else:
            matching[block] = {method for count, method, _, _ in attempts if count == 0}
            declared = _unwrap(section.get("ties")) if isinstance(section, dict) else None
            if isinstance(declared, str) and declared.lower() in TIES:
                matching[block].intersection_update([declared.lower()])
    if len(matching) == 2:
        check.compatible_ties = [method for method in TIES if method in matching["cox"] & matching["ph"]]
        if check.compatible_ties:
            check.ties = dict.fromkeys(matching, check.compatible_ties[0])
        else:
            check.problems.append("cox_model and ph_test do not match one common fit and its stated ties, if any")
    return check


def km_landmarks(reference: dict[str, Row]) -> dict:
    """Right-continuous KM estimates by group, without extrapolation past last follow-up."""
    landmarks = {}
    for group in ("low", "high"):
        rows = sorted((row for row in reference.values() if row.group == group), key=lambda row: row.time_days)
        at_risk = len(rows)
        survival = 1.0
        checkpoints = [365.25 * year for year in (1, 3, 5, 10) if 365.25 * year < rows[-1].time_days]
        estimates = []
        for day, observations in groupby(rows, key=lambda row: row.time_days):
            while checkpoints and checkpoints[0] < day:
                estimates.append([checkpoints.pop(0), round(survival, 4)])
            events = [row.status for row in observations]
            survival *= 1 - sum(events) / at_risk
            at_risk -= len(events)
        estimates.append([rows[-1].time_days, round(survival, 4)])
        landmarks[group] = estimates
    return landmarks


def validate_png(payload: bytes):
    """Reject broken, blank and full-field noise images; return pixels, not file metadata."""
    from PIL import Image, ImageChops, ImageStat

    signature = b"\x89PNG\r\n\x1a\n"
    if not payload.startswith(signature):
        raise InvalidOutput("km_plot.png has no PNG signature")
    offset, width, height, idat, saw_end = len(signature), None, None, [], False
    while offset + 12 <= len(payload):
        length = struct.unpack(">I", payload[offset:offset + 4])[0]
        kind = payload[offset + 4:offset + 8]
        start, end = offset + 8, offset + 8 + length
        if end + 4 > len(payload):
            raise InvalidOutput("km_plot.png has a truncated chunk")
        data = payload[start:end]
        if binascii.crc32(kind + data) & 0xFFFFFFFF != struct.unpack(">I", payload[end:end + 4])[0]:
            raise InvalidOutput("km_plot.png has a chunk with a wrong checksum")
        if kind == b"IHDR":
            if length != 13 or width is not None:
                raise InvalidOutput("km_plot.png has an invalid IHDR chunk")
            width, height = struct.unpack(">II", data[:8])
        elif kind == b"IDAT":
            idat.append(data)
        elif kind == b"IEND":
            saw_end = True
            break
        offset = end + 4
    if width is None or not idat or not saw_end:
        raise InvalidOutput("km_plot.png lacks a required chunk")
    if width < 320 or height < 240 or width * height > 100_000_000:
        raise InvalidOutput(f"km_plot.png is {width}x{height} pixels (at least 320x240 required)")
    try:
        pixels = zlib.decompressobj().decompress(b"".join(idat), 64_000_000)
    except zlib.error as exc:
        raise InvalidOutput("km_plot.png has invalid compressed pixel data") from exc
    if len(pixels) < height:
        raise InvalidOutput("km_plot.png lacks pixel data")
    try:
        with Image.open(io.BytesIO(payload)) as image:
            image.verify()
        with Image.open(io.BytesIO(payload)) as image:
            rendered = image.convert("RGBA")
    except (OSError, ValueError, SyntaxError, EOFError, struct.error, zlib.error, Image.DecompressionBombError) as exc:
        raise InvalidOutput(f"km_plot.png does not decode: {type(exc).__name__}: {str(exc)[:200]}") from exc
    rgb = Image.new("RGB", rendered.size, "white")
    rgb.paste(rendered, mask=rendered.getchannel("A"))
    differences = []
    for left in (0, (width - 128) // 2, width - 128):
        for top in (0, (height - 128) // 2, height - 128):
            patch = rgb.crop((left, top, left + 128, top + 128))
            delta = ImageChops.difference(patch, ImageChops.offset(patch, 1, 0))
            differences.append(sum(ImageStat.Stat(delta).mean) / 3)
    if min(differences) > 50:
        raise InvalidOutput("km_plot.png has dense pixel noise throughout the image")
    rgb.thumbnail((2000, 2000))
    variation = max(high - low for low, high in rgb.getextrema())
    if variation < 8 or max(ImageStat.Stat(rgb).stddev) < 1.0:
        raise InvalidOutput("km_plot.png has no visible variation")
    return rgb


# -- the reward ---------------------------------------------------------------------------------------

def reward(*, syntax_ok: bool, cohort_regenerated: bool, results_regenerated: bool) -> float:
    value = (W_GATED + W_SYNTAX * syntax_ok + W_RERUN_COHORT * cohort_regenerated
             + W_RERUN_RESULTS * results_regenerated)
    return round(min(1.0, max(0.0, value)), 6)
