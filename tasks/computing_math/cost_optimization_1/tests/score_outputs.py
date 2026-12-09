"""Score optimization_report.json and savings_summary.csv for computing_math/cost_optimization_1.

The four parts and their weights are v1.1's (scripts/score_outputs.py): resource coverage 0.30,
actions 0.30, savings 0.25, completeness 0.15.

Expected findings (assets/expected.json, derived from input/ by the brief's six rules): 17
resources. EC2 downsizes (rule 1) carry the instance's facts, not one target:

    i-0a1b2c3d4e5f web-prod-1   r5.2xlarge $580   CPU 3%  mem 12%  qualifying: t3.xlarge
    i-1b2c3d4e5f6g web-prod-2   m5.4xlarge $920   CPU 7%  mem 15%  qualifying: r5.xlarge, m5.2xlarge,
                                                                  r5.2xlarge, c5.4xlarge (no t3 has 19.2 GB)
    i-5f6g7h8i9j0k web-eu-1     m5.2xlarge $480   CPU 5%  mem 10%  qualifying: t3.large, t3.xlarge
    i-7h8i9j0k1l2m batch-worker m5.xlarge  $240   CPU 2%  mem 8%   qualifying: t3.medium, t3.large, t3.xlarge
    i-9j0k1l2m3n4o analytics-1  r5.4xlarge $1160  CPU 11% mem 20%  qualifying: r5.2xlarge, m5.4xlarge
    i-6q7r8s9t0u1v etl-worker   m5.xlarge  $240   CPU 8%  mem 14%  qualifying: t3.large, t3.xlarge

The other eleven have one savings value each: EC2 terminate (EBS) 40 / 24 / 40, db-legacy 200
(terminate), db-staging 525 (change-deployment), S3 backup-archive 408.52, logs-2024 19.70,
compliance-archive 58.20 (change-storage-class), and the dashboard-only nat-gw-prod-01 330
(add-vpc-endpoints), eip-unused-3 3.65 (release or terminate) and cw-loggroup-old-processor 110
(change-retention; also written cw-loggroup-/aws/lambda/old-processor or /aws/lambda/old-processor).

Resource IDs are compared lowercased with every character other than a-z and 0-9 dropped, in the
coverage, the per-resource items and the CSV against the report (v1.1 only trimmed and
lowercased). The dashboard wraps the log group's name across two lines, and v1.1 runs wrote
cw-loggroup-aws/lambda/old-processor and cw-loggroup/aws/lambda/old-processor; these and an OCR
line break inside the name now match the CloudWatch alias. No two of the 35 resources in the
inputs, nor the aliases, are equal after this.

Coverage: F1 between the distinct resource IDs of the recommendations and the 17 expected IDs.

Actions: per matched resource, the action with case ignored and "-", "_" and spaces treated
alike equals the expected token (v1.1 compared exact strings against a vocabulary its brief never
gave). Mean over matched resources.

Savings: per matched resource, 1 when all of these hold, else 0 (v1.1 gave full credit within 20%
of a reference whose six EC2 targets broke the 2x rule, and never looked at the target, the costs
or their arithmetic):
- current_monthly_cost - projected_monthly_cost is within $1 of monthly_savings, and
  projected_monthly_cost is not negative;
- EC2 downsize: recommended_config (a string, or an object read as its JSON text) names exactly one
  instance type of the pricing table other than the current one. That type must give vCPUs >=
  2 x vCPUs x avg_cpu_pct / 100 and memory >= 2 x memory x avg_memory_pct / 100, cost less than the
  instance's current monthly cost, and be a t3 type when avg_cpu_pct < 10 and some t3 type
  qualifies. monthly_savings is then within $1 of the current cost minus its price, and
  projected_monthly_cost within $1 of its price, or of its price plus the instance's own EBS
  (ebs_storage_gb / 100 x $8: 16 / 40 / 16 / 8 / 40 / 8) when current_monthly_cost carries that
  same EBS on top of the CSV's cost; the savings are the same either way. Any qualifying type is
  accepted, not only the cheapest: the brief asks for a smaller type with headroom, not the
  cheapest one.
- EC2 terminate of the three stopped instances: current_monthly_cost within $1 of the retained EBS
  (40 / 24 / 40), what a stopped instance still costs; the CSV's $0 is its compute only. With
  projected cost not negative, this is the one form of these rows that adds up to the
  total_current_cost below.
- logs-2024 (last accessed 180 days ago): recommended_config names Glacier Deep Archive and not
  Glacier Flexible Retrieval (read like the EC2 target: its lowercase letters and digits contain
  "deeparchive" and not "flexible"). The two classes' savings differ by $0.78, inside the $1
  tolerance; for backup-archive and compliance-archive the wrong class is $4.68 and $7.80 off and
  fails on the savings.
- every finding other than a downsize: monthly_savings within $1 of its value above.
Mean over matched resources.

Completeness: v1.1's 17 checks.
- The six executive_summary fields are numbers; besides, total_current_cost is within $0.01 of
  12,689.65 (assets/expected.json), the brief's sum of the current monthly costs of all 35 resources
  analyzed: the CSV's billed costs of its 32 resources (12,042), with the three stopped EC2
  instances at their retained EBS (40 + 24 + 40) instead of the CSV's $0, plus the dashboard's
  nat-gw-prod-01 425, eip-unused-3 3.65 and log group 115. total_projected_savings is within $1 of
  the sum of monthly_savings over the recommendations, projected_cost_after_optimization within $1
  of total_current_cost - total_projected_savings, savings_percentage within 0.5 percentage points
  of total_projected_savings / total_current_cost x 100 (whole-percent rounding passes), and
  resources_with_recommendations equals the number of recommendations (or of distinct resources);
  these three use the report's own total_current_cost. total_resources_analyzed is only a number.
- Every recommendation has resource_id, resource_type, name, action and reason as non-empty text,
  current_config and recommended_config as any non-empty value (v1.1 required strings), and the
  three costs as numbers.
- savings_summary.csv has the seven columns.

Gates (score 0), as v1.1: a missing or unreadable report or CSV, a report that is not an object,
no recommendations array, a negative total_current_cost or total_projected_savings, savings above
the current cost, a CSV column missing, or CSV rows that are not the report's resources with the
same actions and amounts. Relaxed from v1.1: amounts agree within $0.50 (v1.1: 1e-6), so a CSV
rounded to whole dollars passes; a total row (a resource_id that starts with "total" or "grand
total", trimmed and case-insensitive, such as "TOTAL:", "Total savings" or "Grand Total (USD)", or
no resource_id and such a label in another cell; no resource ID starts with "total") is optional
and its cells are ignored; a
resource listed several times needs as many rows in both files and its amounts are not compared;
header names are trimmed and case-insensitive; an amount the report itself does not give as a
number is not compared (its own checks fail instead).

A resource listed more than once in the recommendations counts once for coverage, and its action
and savings score 0 (v1.1 scored the whole submission 0).

Numbers are JSON numbers (not booleans) or text with an optional "$", thousands separators and a
trailing "%". NaN, infinity, integers past the float range and other text are not numbers: the
item that needs them is not satisfied, and nothing raises.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from typing import Any

WEIGHTS = {"coverage": 0.30, "action": 0.30, "savings": 0.25, "completeness": 0.15}
CSV_COLUMNS = ["resource_id", "resource_type", "name", "action", "current_cost", "projected_cost",
               "monthly_savings"]
SUMMARY_FIELDS = ["total_current_cost", "total_projected_savings", "projected_cost_after_optimization",
                  "savings_percentage", "total_resources_analyzed", "resources_with_recommendations"]
TEXT_FIELDS = ["resource_id", "resource_type", "name", "action", "reason"]
CONFIG_FIELDS = ["current_config", "recommended_config"]
COST_FIELDS = ["current_monthly_cost", "projected_monthly_cost", "monthly_savings"]
MONEY_TOLERANCE = 1.0
TOTAL_TOLERANCE = 0.01
CSV_TOLERANCE = 0.5
PERCENT_TOLERANCE = 0.5
TOTAL_LABEL = re.compile(r"(?:grand\s+)?total")
NUMBER = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
NOT_ALNUM = re.compile(r"[^0-9a-z]+")
# S3 classes a recommended_config can name, by a mark in its lowercase letters and digits.
STORAGE_CLASSES = {"glacier-deep-archive": "deeparchive", "glacier-flexible": "flexible"}


class Gate(Exception):
    """A v1.1 hard gate: the submission scores 0."""


# ---- values ---------------------------------------------------------------------------------

def to_number(value: Any) -> float | None:
    """A finite float from a JSON number or numeric text ("$1,160.00", "32.03%"), else None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        try:
            number = float(value)
        except OverflowError:
            return None
    elif isinstance(value, float):
        number = value
    elif isinstance(value, str):
        text = value.strip().replace(",", "")
        sign = ""
        if text[:1] in ("+", "-"):
            sign, text = text[0], text[1:].lstrip()
        if text.startswith("$"):
            text = text[1:].lstrip()
        if text.endswith("%"):
            text = text[:-1].rstrip()
        if not NUMBER.fullmatch(text):
            return None
        try:
            number = float(sign + text)
        except (ValueError, OverflowError):
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def nonempty_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (dict, list)):
        return bool(value)
    return True


def norm_action(value: Any) -> str:
    return re.sub(r"[-_\s]+", "-", str(value).strip().lower()).strip("-") if isinstance(value, str) else ""


def id_key(text: str) -> str:
    """The comparison form of a resource ID: lowercase letters and digits only."""
    return NOT_ALNUM.sub("", text.lower())


def is_total_label(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    return TOTAL_LABEL.match(value.strip().lower()) is not None


def shown(value: Any) -> Any:
    """A JSON-safe echo of an agent value for the details."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value if not isinstance(value, str) else value[:200]
    if isinstance(value, (int, float)):
        number = to_number(value)
        return number if number is not None else str(value)[:40]
    return json.dumps(value, ensure_ascii=False, default=str)[:200]


# ---- reading --------------------------------------------------------------------------------

def decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8", "replace")


def _parse_int(text: str) -> Any:
    # Past ~300 digits an integer overflows a float; keep it out of Python's int parser limit.
    return int(text) if len(text) <= 300 else math.inf


def load_report(data: bytes | None) -> dict:
    if data is None:
        raise Gate("optimization_report.json missing, not a regular file or too large")
    try:
        report = json.loads(decode(data), parse_int=_parse_int)
    except (ValueError, RecursionError) as exc:
        raise Gate(f"optimization_report.json unreadable: {type(exc).__name__}") from None
    if not isinstance(report, dict):
        raise Gate("optimization_report.json is not a JSON object")
    return report


def load_csv(data: bytes | None) -> tuple[list[str], list[dict[str, str]]]:
    if data is None:
        raise Gate("savings_summary.csv missing, not a regular file or too large")
    try:
        rows = list(csv.reader(io.StringIO(decode(data))))
    except (csv.Error, ValueError) as exc:
        raise Gate(f"savings_summary.csv unreadable: {type(exc).__name__}") from None
    if not rows:
        raise Gate("savings_summary.csv is empty")
    header = [cell.strip().lower() for cell in rows[0]]
    records = []
    for row in rows[1:]:
        record: dict[str, str] = {}
        for name, cell in zip(header, row):
            record.setdefault(name, cell)
        records.append(record)
    return header, records


# ---- expected findings ----------------------------------------------------------------------

class Expected:
    def __init__(self, doc: dict) -> None:
        self.types = {name: (float(t["vcpus"]), float(t["memory_gb"]), float(t["monthly_price_usd"]))
                      for name, t in doc["ec2_types"].items()}
        self.findings = {id_key(f["resource_id"]): f for f in doc["findings"]}
        if len(self.findings) != 17:
            raise ValueError(f"expected.json holds {len(self.findings)} findings, not 17")
        self.total_current_cost = float(doc["total_current_cost"])
        self.ids = {key: f["resource_id"] for key, f in self.findings.items()}
        self.alias = {}
        for key, f in self.findings.items():
            self.alias[key] = key
            for alias in f.get("aliases", []):
                self.alias[id_key(alias)] = key
        names = sorted(self.types, key=len, reverse=True)
        self.type_pattern = re.compile(
            r"(?<![A-Za-z0-9.])(" + "|".join(re.escape(n) for n in names) + r")(?![A-Za-z0-9])", re.I)

    def canonical(self, value: Any) -> str | None:
        if not nonempty_text(value):
            return None
        key = id_key(value)
        return self.alias.get(key, key)

    def qualifies(self, finding: dict, name: str) -> bool:
        vcpus, memory, price = self.types[name]
        need_cpu = 2 * finding["vcpus"] * finding["avg_cpu_pct"] / 100
        need_mem = 2 * finding["memory_gb"] * finding["avg_memory_pct"] / 100
        return (vcpus >= need_cpu - 1e-9 and memory >= need_mem - 1e-9
                and price < finding["current_monthly_cost"])

    def targets(self, config: Any, current: str) -> set[str]:
        return {m.group(1).lower() for m in self.type_pattern.finditer(config_text(config))} - {current}


def config_text(config: Any) -> str:
    return config if isinstance(config, str) else json.dumps(config, default=str)


def storage_classes(config: Any) -> set[str]:
    key = id_key(config_text(config))
    return {name for name, mark in STORAGE_CLASSES.items() if mark in key}


def near(a: float | None, b: float | None, tolerance: float) -> bool:
    return a is not None and b is not None and abs(a - b) <= tolerance + 1e-9


def savings_item(exp: Expected, finding: dict, rec: dict) -> tuple[bool, str]:
    current = to_number(rec.get("current_monthly_cost"))
    projected = to_number(rec.get("projected_monthly_cost"))
    savings = to_number(rec.get("monthly_savings"))
    if current is None or projected is None or savings is None:
        return False, "a cost is not a number"
    if not near(current - projected, savings, MONEY_TOLERANCE):
        return False, f"current - projected = {current - projected:.2f}, not monthly_savings {savings:.2f}"
    if projected < 0:
        return False, f"projected_monthly_cost {projected:.2f} is negative"
    if "current_type" not in finding:
        if "current_monthly_cost" in finding:
            want = float(finding["current_monthly_cost"])
            if not near(current, want, MONEY_TOLERANCE):
                return False, f"current_monthly_cost {current:.2f}, expected the retained EBS {want:.2f}"
        if "target_storage_class" in finding:
            named = storage_classes(rec.get("recommended_config"))
            if named != {finding["target_storage_class"]}:
                return False, (f"recommended_config names {sorted(named) or 'no Glacier class'}, "
                               f"not {finding['target_storage_class']} alone")
        target = float(finding["monthly_savings"])
        if not near(savings, target, MONEY_TOLERANCE):
            return False, f"monthly_savings {savings:.2f}, expected {target:.2f}"
        return True, "ok"
    found = exp.targets(rec.get("recommended_config"), finding["current_type"])
    if len(found) != 1:
        return False, ("recommended_config names no instance type of the pricing table" if not found
                       else f"recommended_config names several types: {sorted(found)}")
    name = found.pop()
    if not exp.qualifies(finding, name):
        return False, f"{name} lacks 2x CPU/memory headroom or is not cheaper"
    if finding["avg_cpu_pct"] < 10 and not name.startswith("t3."):
        if any(n.startswith("t3.") and exp.qualifies(finding, n) for n in exp.types):
            return False, f"{name} is not t3 although CPU < 10% and a t3 type qualifies"
    price = exp.types[name][2]
    ebs = float(finding["ebs_monthly_cost"])
    with_ebs = (near(current - finding["current_monthly_cost"], ebs, MONEY_TOLERANCE)
                and near(projected, price + ebs, MONEY_TOLERANCE))
    if not (near(projected, price, MONEY_TOLERANCE) or with_ebs):
        return False, f"projected {projected:.2f} is not the {name} price {price:.2f} (or it plus the EBS {ebs:.2f})"
    target = finding["current_monthly_cost"] - price
    if not near(savings, target, MONEY_TOLERANCE):
        return False, f"monthly_savings {savings:.2f}, expected {target:.2f} for {name}"
    return True, f"ok ({name})"


# ---- the CSV against the report -------------------------------------------------------------

def check_csv(exp: Expected, header: list[str], rows: list[dict[str, str]],
              by_id: dict[str, list[dict]]) -> dict:
    missing = [c for c in CSV_COLUMNS if c not in header]
    if missing:
        raise Gate(f"savings_summary.csv lacks columns {missing}")
    csv_by_id: dict[str, list[dict[str, str]]] = {}
    total_rows = 0
    for row in rows:
        cells = [v for v in row.values() if isinstance(v, str)]
        if not any(c.strip() for c in cells):
            continue
        rid = (row.get("resource_id") or "").strip()
        if is_total_label(rid) or (not rid and any(is_total_label(c) for c in cells)):
            total_rows += 1
            continue
        if not rid:
            raise Gate("savings_summary.csv has a row without resource_id")
        if not norm_action(row.get("action")):
            raise Gate(f"savings_summary.csv row {rid!r} has no action")
        csv_by_id.setdefault(exp.canonical(rid), []).append(row)
    if not csv_by_id:
        raise Gate("savings_summary.csv has no resource rows")
    if set(csv_by_id) != set(by_id):
        only_csv = sorted(csv_by_id[k][0]["resource_id"].strip() for k in set(csv_by_id) - set(by_id))
        only_json = sorted(by_id[k][0]["resource_id"].strip() for k in set(by_id) - set(csv_by_id))
        raise Gate("savings_summary.csv and optimization_report.json list different resources: "
                   f"only in CSV {only_csv[:5]}, only in JSON {only_json[:5]}")
    for key, recs in by_id.items():
        crow = csv_by_id[key]
        rid = recs[0]["resource_id"].strip()
        if len(crow) != len(recs):
            raise Gate(f"{rid}: {len(recs)} recommendation(s) but {len(crow)} CSV row(s)")
        if len(recs) > 1:
            continue
        rec, row = recs[0], crow[0]
        if norm_action(row.get("action")) != norm_action(rec.get("action")):
            raise Gate(f"{rid}: CSV action {shown(row.get('action'))!r} differs from the report's")
        for column, field in zip(CSV_COLUMNS[4:], COST_FIELDS):
            want = to_number(rec.get(field))
            if want is None:
                continue  # the report's own value is unusable; that item already fails there
            if not near(to_number(row.get(column)), want, CSV_TOLERANCE):
                raise Gate(f"{rid}: CSV {column} {shown(row.get(column))!r} differs from {field} {want}")
    return {"csv_resource_rows": sum(len(v) for v in csv_by_id.values()), "csv_total_rows": total_rows}


# ---- scoring --------------------------------------------------------------------------------

def score_bundle(report_data: bytes | None, csv_data: bytes | None, expected_doc: dict) -> dict:
    exp = Expected(expected_doc)
    try:
        return _score(exp, report_data, csv_data)
    except Gate as gate:
        return {"reward": 0.0, "gate": str(gate)}


def _score(exp: Expected, report_data: bytes | None, csv_data: bytes | None) -> dict:
    report = load_report(report_data)
    header, rows = load_csv(csv_data)
    recs_raw = report.get("recommendations")
    if not isinstance(recs_raw, list):
        raise Gate("optimization_report.json has no recommendations array")
    summary = report.get("executive_summary")
    summary = summary if isinstance(summary, dict) else {}
    current_total = to_number(summary.get("total_current_cost"))
    savings_total = to_number(summary.get("total_projected_savings"))
    if current_total is not None and current_total < 0:
        raise Gate("negative total_current_cost")
    if savings_total is not None and savings_total < 0:
        raise Gate("negative total_projected_savings")
    if current_total is not None and savings_total is not None and savings_total > current_total:
        raise Gate("total_projected_savings exceeds total_current_cost")

    recs = [r for r in recs_raw if isinstance(r, dict)]
    by_id: dict[str, list[dict]] = {}
    for rec in recs:
        rid = exp.canonical(rec.get("resource_id"))
        if rid is not None:
            by_id.setdefault(rid, []).append(rec)
    given = {key: group[0]["resource_id"].strip() for key, group in by_id.items()}
    csv_details = check_csv(exp, header, rows, by_id)

    predicted, reference = set(by_id), set(exp.findings)
    matched = predicted & reference
    precision = len(matched) / len(predicted) if predicted else 0.0
    recall = len(matched) / len(reference)
    coverage = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    per_resource = {}
    action_hits = savings_hits = 0
    for rid in sorted(matched):
        finding = exp.findings[rid]
        if len(by_id[rid]) > 1:
            per_resource[exp.ids[rid]] = {"action": False, "savings": False,
                                          "why": f"listed {len(by_id[rid])} times"}
            continue
        rec = by_id[rid][0]
        action_ok = norm_action(rec.get("action")) in finding["actions"]
        savings_ok, why = savings_item(exp, finding, rec)
        action_hits += action_ok
        savings_hits += savings_ok
        per_resource[exp.ids[rid]] = {"action": action_ok, "action_given": shown(rec.get("action")),
                                      "savings": savings_ok, "why": why}
    action_score = action_hits / len(matched) if matched else 0.0
    savings_score = savings_hits / len(matched) if matched else 0.0

    rec_savings = [to_number(r.get("monthly_savings")) for r in recs]
    savings_sum = sum(rec_savings) if recs and None not in rec_savings else None
    after = to_number(summary.get("projected_cost_after_optimization"))
    percent = to_number(summary.get("savings_percentage"))
    count = to_number(summary.get("resources_with_recommendations"))
    checks = {
        "summary_total_current_cost": near(current_total, exp.total_current_cost, TOTAL_TOLERANCE),
        "summary_total_projected_savings": near(savings_total, savings_sum, MONEY_TOLERANCE),
        "summary_projected_cost_after_optimization": (
            current_total is not None and savings_total is not None
            and near(after, current_total - savings_total, MONEY_TOLERANCE)),
        "summary_savings_percentage": (
            current_total is not None and current_total > 0 and savings_total is not None
            and near(percent, savings_total / current_total * 100, PERCENT_TOLERANCE)),
        "summary_total_resources_analyzed": to_number(summary.get("total_resources_analyzed")) is not None,
        "summary_resources_with_recommendations": count is not None and count in (len(recs), len(predicted)),
    }
    every = bool(recs_raw) and len(recs) == len(recs_raw)
    for field in TEXT_FIELDS:
        checks[f"every_recommendation_has_{field}"] = every and all(nonempty_text(r.get(field)) for r in recs)
    for field in CONFIG_FIELDS:
        checks[f"every_recommendation_has_{field}"] = every and all(nonempty_value(r.get(field)) for r in recs)
    for field in COST_FIELDS:
        checks[f"every_recommendation_has_{field}"] = every and all(to_number(r.get(field)) is not None for r in recs)
    checks["savings_summary_has_expected_columns"] = all(c in header for c in CSV_COLUMNS)
    completeness = sum(checks.values()) / len(checks)

    reward = (WEIGHTS["coverage"] * coverage + WEIGHTS["action"] * action_score
              + WEIGHTS["savings"] * savings_score + WEIGHTS["completeness"] * completeness)
    return {
        "reward": round(min(1.0, max(0.0, reward)), 6),
        "coverage_f1": round(coverage, 6),
        "action_score": round(action_score, 6),
        "savings_score": round(savings_score, 6),
        "completeness_score": round(completeness, 6),
        "missing_resource_ids": sorted(exp.ids[k] for k in reference - predicted),
        "unexpected_resource_ids": sorted(given[k] for k in predicted - reference)[:20],
        "duplicate_resource_ids": sorted(given[k] for k, v in by_id.items() if len(v) > 1),
        "per_resource": per_resource,
        "failed_completeness_checks": sorted(k for k, v in checks.items() if not v),
        "summary_recomputed": {"sum_of_monthly_savings": None if savings_sum is None else round(savings_sum, 2)},
        **csv_details,
    }
