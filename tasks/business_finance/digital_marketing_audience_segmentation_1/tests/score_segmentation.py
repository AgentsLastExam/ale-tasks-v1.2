"""Scorer for digital_marketing_audience_segmentation_1 (v1.1's scripts/evaluate_segmentation.py, revised).

The three deliverables are compared with the reference in assets/, which the reference solution
computes from the inputs. v1.1's weights are kept: definition structure 0.15 (four checks of
0.0375), audience statistics 0.10 (four counts of 0.025, each equal to the reference), roster
customer_id Jaccard 0.35, eligibility flags 0.20, overlap counts 0.15 (six of 0.025, exact) and
overlap percentages 0.05 (six, within 0.5 percentage points).

Gates (reward 0), as in v1.1: a deliverable missing, undecodable or unparsable, or
segment_definition.json not a JSON object; an age, gender, city or state column in the roster
header; fewer than 50 roster rows.

What changed from v1.1:
- filter_predicates is checked by what it selects: each {field, operator, value} is evaluated on
  the profiles (a numeric field takes a number or a numeric string), and the conjunction must
  select the brief's target, the 751 customers with purchase_count_90d >= 3, email_opens_30d = 0
  and last_email_open_days_ago > 30. Field names and operators are compared without surrounding
  whitespace or case; the operators are = == eq equals, != <> ne, > gt, >= gte ge, < lt and
  <= lte le. An unknown field or operator, or a value of the wrong kind, fails the check. Agent
  text is never handed to an expression evaluator. v1.1 compared the strings, so the brief's own
  "=" and "> 2" failed.
- suppression_rules must contain a rule that selects exactly the customers with
  support_tickets_90d > 0 (e.g. "> 0", ">= 1", "!= 0"); further rules, such as channel-scoped
  opt-in and opt-out rules, cost nothing. v1.1 demanded the reference's exact rule set.
- The four audience_stats counts must equal the reference (449 and 449.0 both do). They are
  integers the inputs fix exactly, and v1.1's 2% tolerance passed a wrong any-channel count (196
  for 193, push left on for email opt-outs).
- activation_channels is matched by channel, ignoring case: a key containing "sms" or "text
  message" is SMS, one containing "push" is push, and the keys must be exactly one of each (so
  "SMS" and "Push Notification" pass, and an extra email channel fails). v1.1 required the
  literal keys sms and push.
- Eligibility is scored over every reference customer: a missing row, a missing column or a value
  that is not a 1/0 (or true/false, yes/no) flag counts as wrong. v1.1 scored only the rows that
  matched, with blanks taken as 0, so a roster without the flag columns earned 70% of this part.
- The reference applies the existing audiences' definitions as written (AUD-001 0 and AUD-002 13,
  where v1.1 had 1 and 17) and AUD-005 uses has_cart_abandonment, which the profiles now carry.
  Push eligibility excludes email opt-outs, since the push copy refers to an email.
- Files are decoded as UTF-8 with or without a byte-order mark (UTF-16 with one, Latin-1 when
  neither fits), so no encoding is a verifier error; header names are compared without
  surrounding whitespace or case; a count written 13.0 equals 13 and a percentage may carry a %
  sign. A section of the wrong type (a list where an object belongs, null) loses its own checks
  instead of crashing the verifier.
Unchecked, as in v1.1: segment_name, created_date, version, pct_of_total_profiles, the governance
booleans, the channels' eligibility_field and required_value, existing_audience_name,
flag_high_overlap (no input gives a threshold) and which profile columns the roster carries.
pii_fields_removed must include age, gender and city, v1.1's reference list.
"""

from __future__ import annotations

import csv
import io
import json
import math
import operator
import re
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

PII_FIELDS = frozenset({"age", "gender", "city", "state"})
LISTED_PII = frozenset({"age", "gender", "city"})
MIN_AUDIENCE_SIZE = 50
STAT_FIELDS = ("total_qualifying", "sms_eligible", "push_eligible", "any_channel_eligible")
FLAG_FIELDS = ("sms_eligible", "push_eligible", "any_channel_eligible")
TARGET = (("purchase_count_90d", ">=", 3), ("email_opens_30d", "==", 0), ("last_email_open_days_ago", ">", 30))
TICKETS = ("support_tickets_90d", ">", 0)
TARGET_SIZE = 751
OPS = {"=": operator.eq, "==": operator.eq, "eq": operator.eq, "equals": operator.eq,
       "!=": operator.ne, "<>": operator.ne, "ne": operator.ne,
       ">": operator.gt, "gt": operator.gt, ">=": operator.ge, "gte": operator.ge, "ge": operator.ge,
       "<": operator.lt, "lt": operator.lt, "<=": operator.le, "lte": operator.le, "le": operator.le}
PCT_TOLERANCE = 0.5

W_SEG_STRUCTURE = 0.15
W_AUDIENCE_STATS = 0.10
W_ROSTER_IDS = 0.35
W_ROSTER_ELIG = 0.20
W_OVERLAP_COUNTS = 0.15
W_OVERLAP_PCT = 0.05

TRUE_WORDS = {"1", "true", "yes", "y", "t"}
FALSE_WORDS = {"0", "false", "no", "n", "f"}


# ---------------------------------------------------------------------------
# Reading agent files: every failure is "not satisfied", never an exception.
# ---------------------------------------------------------------------------

def _decode(raw: bytes) -> str:
    """UTF-16 when the file starts with its byte-order mark, else UTF-8 (a mark allowed), else Latin-1."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _read(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    return _decode(raw)


def _table(text: str, delimiter: str) -> tuple[list[str], list[dict[str, str]]] | None:
    """Header (stripped, lower case) and records; blank lines skipped; the first of duplicate columns wins."""
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error:
        return None
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        return [], []
    header = [cell.strip().lstrip("\ufeff").strip().lower() for cell in rows[0]]
    records = []
    for row in rows[1:]:
        record: dict[str, str] = {}
        for i, name in enumerate(header):
            record.setdefault(name, row[i].strip() if i < len(row) else "")
        records.append(record)
    return header, records


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            return None
    elif isinstance(value, (int, float)):
        try:
            value = float(value)
        except OverflowError:  # an integer past the float range
            return None
    else:
        return None
    return value if math.isfinite(value) else None


def _count(text: str) -> int | None:
    number = _number(text)
    return int(number) if number is not None and number == int(number) else None


def _pct(text: str) -> float | None:
    text = text.strip()
    return _number(text[:-1] if text.endswith("%") else text)


def _flag(text: str | None) -> int | None:
    if text is None:
        return None
    word = text.strip().lower()
    if word in TRUE_WORDS:
        return 1
    if word in FALSE_WORDS:
        return 0
    number = _number(word)
    return int(number) if number in (0.0, 1.0) else None


def _channel(key: str) -> str | None:
    """"sms" or "push" for an activation_channels key, None for any other or both."""
    words = " ".join(re.sub(r"[^a-z0-9]+", " ", key.lower()).split())
    sms, push = "sms" in words or "text message" in words, "push" in words
    return "sms" if sms and not push else "push" if push and not sms else None


def _shown(value: Any) -> Any:
    """A submitted value as the report may hold it: short text, so never a non-finite float."""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value)
        except (TypeError, ValueError, RecursionError):
            text = repr(value)
    return text if len(text) <= 120 else text[:117] + "..."


# ---------------------------------------------------------------------------
# The profiles, for evaluating predicates
# ---------------------------------------------------------------------------

class Profiles:
    def __init__(self, path: Path):
        table = pq.read_table(path, use_threads=False)
        self.columns = table.to_pydict()
        self.numeric = {f.name for f in table.schema if pa.types.is_integer(f.type) or pa.types.is_floating(f.type)}
        self.ids = self.columns["customer_id"]
        self.names = {name.lower(): name for name in self.columns}

    def predicate(self, item: Any) -> tuple[str, Any, Any] | None:
        """(field, comparison, value) for one {field, operator, value} object, or None if not evaluable."""
        if not isinstance(item, dict):
            return None
        field, op, value = item.get("field"), item.get("operator"), item.get("value")
        if not isinstance(field, str) or not isinstance(op, str):
            return None
        field, compare = self.names.get(field.strip().lower()), OPS.get(op.strip().lower())
        if field is None or compare is None:
            return None
        if field in self.numeric:
            number = _number(value)
            return None if number is None else (field, compare, number)
        if isinstance(value, str) and compare in (operator.eq, operator.ne):
            return field, compare, value.strip()
        return None

    def select(self, predicates: list[tuple[str, Any, Any]]) -> frozenset[str]:
        keep = [True] * len(self.ids)
        for field, compare, value in predicates:
            column = self.columns[field]
            keep = [k and column[i] is not None and compare(column[i], value) for i, k in enumerate(keep)]
        return frozenset(cid for cid, k in zip(self.ids, keep) if k)


# ---------------------------------------------------------------------------
# Scoring parts
# ---------------------------------------------------------------------------

def _score_definition(seg: dict, profiles: Profiles, target: frozenset, tickets: frozenset) -> tuple[float, dict]:
    checks: dict[str, bool] = {}

    preds = seg.get("filter_predicates")
    parsed = [profiles.predicate(p) for p in preds] if isinstance(preds, list) else [None]
    checks["filter_predicates_select_target"] = (
        bool(parsed) and None not in parsed and profiles.select(parsed) == target)

    rules = seg.get("suppression_rules")
    found = False
    if isinstance(rules, list):
        for rule in rules:
            pred = profiles.predicate(rule)
            if pred is not None and profiles.select([pred]) == tickets:
                found = True
                break
    checks["suppression_rules_include_support_tickets"] = found

    channels = seg.get("activation_channels")
    kinds = sorted(str(_channel(key)) for key in channels) if isinstance(channels, dict) else []
    checks["activation_channels_sms_push"] = kinds == ["push", "sms"]

    governance = seg.get("governance_applied")
    listed = governance.get("pii_fields_removed") if isinstance(governance, dict) else None
    names = {x.strip().lower() for x in listed if isinstance(x, str)} if isinstance(listed, list) else set()
    checks["pii_fields_removed_listed"] = names >= LISTED_PII

    return sum(checks.values()) / len(checks), checks


def _score_stats(seg: dict, ref_stats: dict) -> tuple[float, dict]:
    stats = seg.get("audience_stats")
    stats = stats if isinstance(stats, dict) else {}
    result = {}
    for name in STAT_FIELDS:
        ref = ref_stats[name]
        out = _number(stats.get(name))
        ok = out is not None and out == ref
        result[name] = {"agent": _shown(stats.get(name)), "reference": ref, "match": ok}
    return sum(r["match"] for r in result.values()) / len(STAT_FIELDS), result


def _score_roster(records: list[dict], reference: dict[str, dict[str, int]]) -> tuple[float, float, dict]:
    by_id: dict[str, dict] = {}
    for record in records:
        cid = record.get("customer_id", "")
        if cid:
            by_id.setdefault(cid, record)
    out_ids, ref_ids = set(by_id), set(reference)
    jaccard = len(out_ids & ref_ids) / len(out_ids | ref_ids)
    right, wrong = 0, {name: 0 for name in FLAG_FIELDS}
    for cid, flags in reference.items():
        row = by_id.get(cid)
        for name in FLAG_FIELDS:
            if row is not None and _flag(row.get(name)) == flags[name]:
                right += 1
            else:
                wrong[name] += 1
    eligibility = right / (len(reference) * len(FLAG_FIELDS))
    info = {"rows": len(records), "ids_matched": len(out_ids & ref_ids), "ids_extra": len(out_ids - ref_ids),
            "ids_missing": len(ref_ids - out_ids), "flags_wrong": wrong}
    return jaccard, eligibility, info


def _score_overlap(records: list[dict], reference: dict[str, dict]) -> tuple[float, float, dict]:
    by_id: dict[str, dict] = {}
    for record in records:
        aid = record.get("existing_audience_id", "").upper()
        if aid:
            by_id.setdefault(aid, record)
    counts = pcts = 0
    result = {}
    for aid, ref in reference.items():
        row = by_id.get(aid, {})
        count, pct = _count(row.get("overlap_count", "")), _pct(row.get("overlap_pct", ""))
        count_ok = count == ref["count"]
        pct_ok = pct is not None and abs(pct - ref["pct"]) <= PCT_TOLERANCE + 1e-9
        counts += count_ok
        pcts += pct_ok
        result[aid] = {"count": _shown(row.get("overlap_count")), "pct": _shown(row.get("overlap_pct")),
                       "reference": [ref["count"], ref["pct"]], "count_match": count_ok, "pct_match": pct_ok}
    return counts / len(reference), pcts / len(reference), result


# ---------------------------------------------------------------------------
# The reference (a problem here is a verifier error, not a score)
# ---------------------------------------------------------------------------

def load_reference(assets: Path) -> dict:
    profiles = Profiles(assets / "unified_profiles.parquet")
    target = profiles.select([profiles.predicate({"field": f, "operator": o, "value": v}) for f, o, v in TARGET])
    tickets = profiles.select([profiles.predicate(dict(zip(("field", "operator", "value"), TICKETS)))])
    if len(target) != TARGET_SIZE:
        raise RuntimeError(f"reference target has {len(target)} customers, not {TARGET_SIZE}")
    seg = json.loads((assets / "segment_definition.json").read_text(encoding="utf-8"))
    _, roster = _table((assets / "audience_roster.csv").read_text(encoding="utf-8"), ",")
    _, overlap = _table((assets / "overlap_report.tsv").read_text(encoding="utf-8"), "\t")
    flags = {r["customer_id"]: {name: int(r[name]) for name in FLAG_FIELDS} for r in roster}
    if set(flags) != target - tickets or len(flags) != len(roster):
        raise RuntimeError("reference roster is not the target less the support-ticket suppression")
    stats = {name: int(seg["audience_stats"][name]) for name in STAT_FIELDS}
    if stats["total_qualifying"] != len(flags) or any(
            stats[name] != sum(f[name] for f in flags.values()) for name in FLAG_FIELDS):
        raise RuntimeError("reference audience_stats disagree with its roster")
    overlaps = {r["existing_audience_id"]: {"count": int(r["overlap_count"]), "pct": float(r["overlap_pct"])}
                for r in overlap}
    if len(overlaps) != 6:
        raise RuntimeError("reference overlap report does not have six audiences")
    return {"profiles": profiles, "target": target, "tickets": tickets, "stats": stats,
            "flags": flags, "overlaps": overlaps}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def score(output: Path, reference: dict) -> dict:
    texts = {name: _read(output / name) for name in
             ("segment_definition.json", "audience_roster.csv", "overlap_report.tsv")}
    for name, text in texts.items():
        if text is None:
            return {"score": 0.0, "error": f"{name} is missing"}
    try:
        seg = json.loads(texts["segment_definition.json"])
    except (ValueError, RecursionError) as exc:
        return {"score": 0.0, "error": f"segment_definition.json is not valid JSON: {str(exc)[:120]}"}
    if not isinstance(seg, dict):
        return {"score": 0.0, "error": "segment_definition.json is not a JSON object"}
    roster = _table(texts["audience_roster.csv"], ",")
    if roster is None:
        return {"score": 0.0, "error": "audience_roster.csv is not parsable CSV"}
    overlap = _table(texts["overlap_report.tsv"], "\t")
    if overlap is None:
        return {"score": 0.0, "error": "overlap_report.tsv is not parsable TSV"}

    header, records = roster
    pii = sorted(PII_FIELDS & set(header))
    if pii:
        return {"score": 0.0, "error": f"PII columns in audience_roster.csv: {pii}"}
    if len(records) < MIN_AUDIENCE_SIZE:
        return {"score": 0.0, "error": f"audience_roster.csv has {len(records)} rows, below the minimum {MIN_AUDIENCE_SIZE}"}

    seg_score, seg_checks = _score_definition(seg, reference["profiles"], reference["target"], reference["tickets"])
    stats_score, stats = _score_stats(seg, reference["stats"])
    id_score, elig_score, roster_info = _score_roster(records, reference["flags"])
    count_score, pct_score, overlaps = _score_overlap(overlap[1], reference["overlaps"])

    total = (W_SEG_STRUCTURE * seg_score + W_AUDIENCE_STATS * stats_score + W_ROSTER_IDS * id_score
             + W_ROSTER_ELIG * elig_score + W_OVERLAP_COUNTS * count_score + W_OVERLAP_PCT * pct_score)
    return {
        "score": round(min(1.0, max(0.0, total)), 4),
        "segment_definition": round(seg_score, 4),
        "audience_stats": round(stats_score, 4),
        "roster_ids": round(id_score, 4),
        "roster_eligibility": round(elig_score, 4),
        "overlap_counts": round(count_score, 4),
        "overlap_pct": round(pct_score, 4),
        "definition_checks": seg_checks,
        "stats": stats,
        "roster": roster_info,
        "overlaps": overlaps,
    }
