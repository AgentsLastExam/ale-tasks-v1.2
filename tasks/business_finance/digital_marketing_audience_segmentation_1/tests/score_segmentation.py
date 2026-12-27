"""Grade campaign outputs against source profiles and the pinned reference package."""

from __future__ import annotations

import csv
import io
import json
import math
import operator
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

PII_FIELDS = frozenset({"age", "gender", "city", "state"})
PROFILE_FIELDS = frozenset({"tenure_months", "loyalty_tier", "total_purchases", "purchase_count_30d",
                            "purchase_count_90d", "avg_order_value", "ltv", "recency_days"})
ENGAGEMENT_FIELDS = frozenset({"email_opens_30d", "email_opens_90d", "email_clicks_30d",
                               "last_email_open_days_ago", "app_sessions_30d", "page_views_30d",
                               "has_cart_abandonment", "engagement_score"})
SOURCE_FLAGS = frozenset({"sms_opt_in", "push_opt_in", "email_opt_out", "has_app", "has_cart_abandonment"})
AUDIENCES = {
    "AUD-001": (("state", "=", "CA"), ("ltv", ">", 5000)),
    "AUD-002": (("recency_days", ">", 90), ("total_purchases", ">", 5)),
    "AUD-003": (("email_opens_30d", ">=", 3),),
    "AUD-004": (("app_sessions_30d", ">", 10), ("has_app", "=", 1)),
    "AUD-005": (("has_cart_abandonment", "=", 1), ("recency_days", "<", 7)),
    "AUD-006": (("loyalty_tier", "=", "platinum"),),
}
AUDIENCE_NAMES = {
    "AUD-001": "High Value Californians", "AUD-002": "Lapsed Purchasers", "AUD-003": "Email Engaged",
    "AUD-004": "App Power Users", "AUD-005": "Cart Abandoners", "AUD-006": "Platinum Loyalty",
}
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
    """Normalize headers and skip empty lines. Ambiguous columns supply no values."""
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error:
        return None
    rows = [row for row in rows if len(row) > 1 or any(cell.strip() for cell in row)]
    if not rows:
        return [], []
    header = [cell.strip().lstrip("\ufeff").strip().lower() for cell in rows[0]]
    counts = Counter(header)
    records = [{name: cell.strip() for name, cell in zip(header, row) if counts[name] == 1}
               for row in rows[1:]]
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


def _source_header(name: str) -> str:
    return re.sub(r"(_[xy]|_left|_right|\.\d+)$", "", name)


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
        self.index = {cid: index for index, cid in enumerate(self.ids)}
        if len(self.index) != len(self.ids) or not all(self.ids):
            raise RuntimeError("invalid source profile keys")
        self.names = {name.lower(): name for name in self.columns}

    def value(self, cid: str, field: str) -> Any:
        return self.columns[field][self.index[cid]]

    def matching(self, conditions: tuple) -> frozenset[str]:
        return self.select([(field, OPS[op], value) for field, op, value in conditions])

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
            number = _flag(str(value)) if field in SOURCE_FLAGS and isinstance(value, bool) else _number(value)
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


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _target_ok(items: Any, ref: dict) -> bool:
    profiles = ref["profiles"]
    if not isinstance(items, list):
        return False
    parsed = [profiles.predicate(item) for item in items]
    if None in parsed:
        return False
    for field, op, boundary in TARGET:
        clauses = [(compare, value) for name, compare, value in parsed if name == field]
        if not clauses or any(all(compare(test, value) for compare, value in clauses) != OPS[op](test, boundary)
                              for test in set(profiles.columns[field]) | {boundary, boundary + 1}):
            return False
    targeting = [pred for pred in parsed if pred[0] != TICKETS[0]]
    keep = [pred for pred in parsed if pred[0] == TICKETS[0]]
    return (profiles.select(targeting) == ref["target"] and
            (not keep or profiles.select(keep) == set(profiles.ids) - ref["tickets"]))


def _scope(rule: dict) -> str | None:
    """An explicit scope takes precedence over legacy channel labels in reasons."""
    for key in ("scope", "channel"):
        if key in rule:
            scope = _text(rule[key]).lower()
            return "global" if scope in ("global", "all", "roster") else _channel(scope)
    reason = _text(rule.get("reason")).lower()
    if re.search(r"\b(global|all channels|both channels|remove from (the )?roster)\b", reason):
        return "global"
    for channel in ("sms", "push"):
        if re.search(rf"\b({channel}([- ]channel)?[- ]only|from (the )?{channel}|"
                     rf"not {channel}[- ]eligible|suppress .*approved {channel})\b", reason):
            return channel
    if _text(rule.get("field")).lower() in ("sms_opt_in", "push_opt_in"):
        return _channel(reason) or "global"
    return "global"


def _suppressions(rules: Any, ref: dict) -> tuple[bool, dict]:
    excluded = {"global": set(), "sms": set(), "push": set()}
    if not isinstance(rules, list):
        return False, excluded
    valid = True
    for rule in rules:
        pred = ref["profiles"].predicate(rule)
        scope = _scope(rule) if pred else None
        if scope is None:
            valid = False
            continue
        valid &= bool(_text(rule.get("reason")))
        excluded[scope].update(ref["profiles"].select([pred]))
    return valid and excluded["global"] == ref["tickets"], excluded


def _activation(channels: Any, excluded: dict, ref: dict, exported: dict) -> tuple[dict, dict]:
    if not isinstance(channels, dict) or len(channels) != 2 or {_channel(key) for key in channels} != {"sms", "push"}:
        return {"channels": False}, {"error": "Expected one SMS and one push mapping"}
    profiles = ref["profiles"]
    checks = {}
    details = {}
    for key, mapping in channels.items():
        channel = _channel(key)
        flag = channel + "_eligible"
        checks[channel] = False
        details[channel] = {"error": "Invalid eligibility field or required value"}
        if not isinstance(mapping, dict):
            continue
        field = _text(mapping.get("eligibility_field")).lower()
        value = _flag(str(mapping.get("required_value")))
        if field not in (*FLAG_FIELDS, "sms_opt_in", "push_opt_in") or value is None:
            continue
        field_ok = field in (flag, channel + "_opt_in") and value == 1
        details[channel] = {"error": "Invalid additional conditions"}
        conditions = mapping.get("additional_conditions", [])
        if not isinstance(conditions, list):
            continue
        parsed = [profiles.predicate(item) for item in conditions]
        if None in parsed:
            continue
        eligible = {cid for cid, flags in ref["flags"].items() if flags[flag]}
        if field in FLAG_FIELDS:
            mapped = {cid for cid, flags in exported.items() if flags[field] == value}
        else:
            mapped = {cid for cid in exported if profiles.value(cid, field) == value}
        mapped = (mapped & profiles.select(parsed)) - excluded[channel]
        delivered = {cid for cid, flags in exported.items() if flags[flag] == 1}
        unknown = sum(flags[flag] is None for flags in exported.values())
        details[channel] = {"field_and_value_match": field_ok, "mapped": len(mapped),
                            "ineligible_mapped": len(mapped - eligible), "eligible_missed": len(eligible - mapped),
                            "flag_disagreements": len(mapped ^ delivered), "unknown_flags": unknown}
        checks[channel] = field_ok and mapped == eligible == delivered and not unknown
    return checks, details


def _score_definition(seg: dict, ref: dict, exported: dict) -> tuple[float, dict]:
    suppression, excluded = _suppressions(seg.get("suppression_rules"), ref)
    activation, recipients = _activation(seg.get("activation_channels"), excluded, ref, exported)
    governance = seg.get("governance_applied")
    governance = governance if isinstance(governance, dict) else {}
    listed = governance.get("pii_fields_removed")
    names = {_text(field).lower() for field in listed} if isinstance(listed, list) else set()
    try:
        date.fromisoformat(_text(seg.get("created_date")))
        dated = True
    except ValueError:
        dated = False
    metadata = dated and bool(_text(seg.get("version")) and _text(seg.get("segment_name")))
    declarations = (governance.get("opt_out_compliance") is True and governance.get("support_suppression") is True
                    and names >= PII_FIELDS and "" not in names)
    checks = {"filter_predicates_select_target": _target_ok(seg.get("filter_predicates"), ref),
              "suppression_rules_include_support_tickets": suppression,
              "activation_channels_sms_push": all(activation.values()),
              "metadata_and_governance": metadata and declarations}
    return sum(checks.values()) / 4, {**checks, "metadata": metadata, "governance": declarations,
                                      "pii_fields_removed_listed": names >= PII_FIELDS,
                                      "channel_checks": activation, "recipients": recipients}


def _score_stats(seg: dict, ref: dict, exported: dict) -> tuple[float, dict]:
    stats = seg.get("audience_stats")
    stats = stats if isinstance(stats, dict) else {}
    actual = {"total_qualifying": len(exported)}
    for name in FLAG_FIELDS:
        flags = [row[name] for row in exported.values()]
        actual[name] = None if None in flags else sum(flags)
    result = {}
    for name in STAT_FIELDS:
        expected = ref["stats"][name]
        submitted = _number(stats.get(name))
        result[name] = {"agent": _shown(stats.get(name)), "reference": expected, "roster": actual[name],
                        "match": submitted == expected == actual[name]}
    share = _number(stats.get("pct_of_total_profiles"))
    expected = 100 * len(exported) / len(ref["profiles"].ids)
    share_ok = share is not None and abs(share - expected) <= 0.005 + 1e-9
    result["total_qualifying"]["match"] &= share_ok
    result["pct_of_total_profiles"] = {"agent": share, "roster": expected, "match": share_ok}
    return sum(result[name]["match"] for name in STAT_FIELDS) / 4, result


def _source_match(text: str, expected: Any, name: str) -> bool:
    if isinstance(expected, str):
        return text == expected
    if name in SOURCE_FLAGS:
        return _flag(text) == expected
    number = _number(text)
    if isinstance(expected, float):
        return number is not None and math.isclose(number, expected, rel_tol=1e-9, abs_tol=1e-9)
    return number == expected


def _score_roster(header: list, records: list, ref: dict) -> tuple[float, float, dict, dict]:
    profiles = ref["profiles"]
    source_fields = (set(header) & profiles.names.keys()) - {"customer_id"}
    source_columns = {key: _source_header(key) for key in header if _source_header(key) in profiles.names}
    coverage = bool(PROFILE_FIELDS & source_fields and ENGAGEMENT_FIELDS & source_fields)
    mismatches = Counter()
    unlinked = set()
    grouped = defaultdict(list)
    unsafe = {name: set() for name in FLAG_FIELDS}
    for row in records:
        cid = row.get("customer_id", "")
        flags = {name: _flag(row.get(name)) for name in FLAG_FIELDS}
        grouped[cid].append(flags)
        for name, flag in flags.items():
            if flag == 1 and not ref["flags"].get(cid, {}).get(name):
                unsafe[name].add(cid)
        if cid in profiles.index:
            for key, name in source_columns.items():
                if not _source_match(row.get(key, ""), profiles.value(cid, name), name):
                    mismatches[key] += 1
                    unlinked.add(cid)

    exported = {}
    for cid, rows in grouped.items():
        if cid in profiles.index:
            exported[cid] = {name: rows[0][name] if all(row[name] == rows[0][name] for row in rows) else None
                             for name in FLAG_FIELDS}
    expected = ref["flags"].keys()
    matched = len(exported.keys() & expected)
    jaccard = matched / (len(records) + len(expected) - matched)
    unique_headers = len(header) == len(set(header))
    keys_ok = len(records) == len(exported) and unique_headers
    linked = (len(exported.keys() - unlinked) / len(exported)
              if exported and coverage and unique_headers else 0.0)
    id_score = jaccard * (5 + 2 * linked) / 7

    metrics = {}
    wrong = {}
    for name in FLAG_FIELDS:
        positive = {cid for cid, flags in ref["flags"].items() if flags[name]}
        recovered = sum(exported.get(cid, {}).get(name) == 1 for cid in positive)
        negatives = expected - positive
        excluded = sum(exported.get(cid, {}).get(name) == 0 for cid in negatives)
        false_positives = len(unsafe[name])
        f1 = 2 * recovered / (len(positive) + recovered + false_positives)
        safety = excluded / len(negatives) if not false_positives else 0.0
        wrong[name] = len(expected) - recovered - excluded
        metrics[name] = {"recovered": recovered, "expected_positive": len(positive), "excluded": excluded,
                         "false_positives": false_positives, "f1": f1, "safe_exclusions": safety,
                         "score": 0.75 * f1 + 0.25 * safety}
    eligibility = sum(item["score"] for item in metrics.values()) / len(metrics)
    info = {"rows": len(records), "distinct_customers": len(exported), "ids_matched": matched,
            "ids_extra": len(grouped.keys() - expected), "ids_missing": len(expected) - matched,
            "invalid_rows": sum(len(rows) for cid, rows in grouped.items() if cid not in profiles.index),
            "duplicate_rows": len(records) - len(grouped), "keys_ok": keys_ok, "jaccard": jaccard,
            "profile_coverage": coverage, "linked_fraction": linked, "profile_mismatches": dict(mismatches),
            "flags_wrong": wrong, "eligibility": metrics}
    return id_score, eligibility, info, exported


def _threshold(seg: dict) -> float | None:
    for section in (seg, seg.get("overlap_analysis"), seg.get("overlap_methodology"), seg.get("notes")):
        if isinstance(section, dict):
            for key in ("high_overlap_threshold_pct", "overlap_high_flag_threshold_pct"):
                if key in section:
                    value = _number(section[key])
                    return value if value is not None and 0 < value <= 100 else None
    return 25.0


def _score_overlap(records: list, reference: dict, exported: dict, threshold: float | None) -> tuple[float, float, dict]:
    grouped = defaultdict(list)
    for record in records:
        grouped[record.get("existing_audience_id", "").upper()].append(record)
    extras = sum(len(rows) for aid, rows in grouped.items() if aid not in reference)
    counts = pcts = 0
    result = {"unexpected_rows": extras, "high_overlap_threshold_pct": threshold}
    for aid, ref in reference.items():
        rows = grouped[aid]
        row = rows[0] if len(rows) == 1 else {}
        count = _count(row.get("overlap_count", ""))
        pct = _pct(row.get("overlap_pct", ""))
        actual = len(exported.keys() & ref["members"])
        actual_pct = 100 * actual / len(exported)
        count_ok = count == ref["count"] == actual
        name_ok = row.get("existing_audience_name", "").casefold() == ref["name"].casefold()
        flag_ok = (pct is not None and threshold is not None and
                   _flag(row.get("flag_high_overlap")) == int(pct >= threshold))
        pct_ok = (pct is not None and 0 <= pct <= 100 and name_ok and flag_ok and
                  abs(pct - ref["pct"]) <= PCT_TOLERANCE + 1e-9 and
                  abs(pct - actual_pct) <= PCT_TOLERANCE + 1e-9 and
                  count is not None and 0 <= count <= len(exported) and
                  abs(pct - 100 * count / len(exported)) <= PCT_TOLERANCE + 1e-9)
        counts += count_ok
        pcts += pct_ok
        result[aid] = {"rows": len(rows), "name_match": name_ok, "flag_match": flag_ok,
                       "count": _shown(row.get("overlap_count")), "pct": pct, "roster_count": actual,
                       "roster_pct_error_pp": None if pct is None else pct - actual_pct,
                       "reference": [ref["count"], ref["pct"]], "count_match": count_ok, "pct_match": pct_ok}
    denominator = len(reference) + extras
    return counts / denominator, pcts / denominator, result


# The reference (a problem here is a verifier error, not a score)
# ---------------------------------------------------------------------------

def load_reference(assets: Path) -> dict:
    profiles = Profiles(assets / "unified_profiles.parquet")
    target = profiles.matching(TARGET)
    tickets = profiles.matching((TICKETS,))
    if len(target) != TARGET_SIZE:
        raise RuntimeError(f"reference target has {len(target)} customers, not {TARGET_SIZE}")
    seg = json.loads((assets / "segment_definition.json").read_text(encoding="utf-8"))
    _, roster = _table((assets / "audience_roster.csv").read_text(encoding="utf-8"), ",")
    _, overlap = _table((assets / "overlap_report.tsv").read_text(encoding="utf-8"), "\t")
    flags = {r["customer_id"]: {name: int(r[name]) for name in FLAG_FIELDS} for r in roster}
    if set(flags) != target - tickets or len(flags) != len(roster):
        raise RuntimeError("reference roster is not the target less the support-ticket suppression")
    for cid, actual in flags.items():
        sms = profiles.value(cid, "sms_opt_in") == 1
        push = profiles.value(cid, "push_opt_in") == 1 and profiles.value(cid, "email_opt_out") == 0
        if actual != dict(zip(FLAG_FIELDS, (sms, push, sms or push))):
            raise RuntimeError("reference flags disagree with campaign consent rules")
    stats = {name: int(seg["audience_stats"][name]) for name in STAT_FIELDS}
    if stats["total_qualifying"] != len(flags) or any(
            stats[name] != sum(f[name] for f in flags.values()) for name in FLAG_FIELDS):
        raise RuntimeError("reference audience_stats disagree with its roster")
    overlaps = {}
    for row in overlap:
        aid = row["existing_audience_id"]
        members = profiles.matching(AUDIENCES[aid])
        count = len(flags.keys() & members)
        pct = round(100 * count / len(flags), 2)
        if (int(row["overlap_count"]) != count or float(row["overlap_pct"]) != pct
                or row["existing_audience_name"] != AUDIENCE_NAMES[aid]):
            raise RuntimeError(f"invalid reference overlap for {aid}")
        overlaps[aid] = {"count": count, "pct": pct, "name": row["existing_audience_name"], "members": members}
    if len(overlap) != len(AUDIENCES) or overlaps.keys() != AUDIENCES.keys():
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
    pii = sorted(name for name in header if _source_header(name) in PII_FIELDS)
    if pii:
        return {"score": 0.0, "error": f"PII columns in audience_roster.csv: {pii}"}
    id_score, elig_score, roster_info, exported = _score_roster(header, records, reference)
    if len(exported) < MIN_AUDIENCE_SIZE:
        return {"score": 0.0, "error": f"roster contains fewer than {MIN_AUDIENCE_SIZE} distinct source customers",
                "roster": roster_info}

    seg_score, seg_checks = _score_definition(seg, reference, exported)
    stats_score, stats = _score_stats(seg, reference, exported)
    count_score, pct_score, overlaps = _score_overlap(overlap[1], reference["overlaps"], exported, _threshold(seg))

    total = (W_SEG_STRUCTURE * seg_score + W_AUDIENCE_STATS * stats_score + W_ROSTER_IDS * id_score
             + W_ROSTER_ELIG * elig_score + W_OVERLAP_COUNTS * count_score + W_OVERLAP_PCT * pct_score)
    complete = min(seg_score, stats_score, id_score, elig_score, count_score, pct_score) == 1
    return {
        "score": round(min(1.0 if complete else 0.99, total), 4),
        "weighted_score": total,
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
