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

Count each expected finding once, never per attempt. Half of its action credit is for a
supported choice of action, half for a valid implementation. Extra recommendations reduce
precision and can dilute both hit rates. CSV errors invalidate only the corresponding hit.

Savings require a supported action, the operational target, both priced endpoints, the savings
and row arithmetic. EC2 is priced against the submitted qualifying type, not the cheapest
one. Only stopped instances carry EBS. The fixed March facts below supplement the original
asset, which need not include endpoints or an explicit tier for every bucket.

Completeness retains the 17 checks, including portfolio arithmetic and exact inventory count.
Orbit judges contextual claims against audited facts, with separate evidence per criterion.
Machine-readable amounts, action labels, EC2 capacity rules and cross-file agreement remain
deterministic. Unpaired or repeated rows lose only their row hits. Unusable reports cannot
supply recommendations; unusable CSVs do not erase report coverage and completeness.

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
INVENTORY_SIZE = 35
STOPPED = {'i-4e5f6g7h8i9j': ('r5.xlarge', 45, 500), 'i-8i9j0k1l2m3n': ('t3.large', 30, 300),
           'i-5p6q7r8s9t0u': ('m5.2xlarge', 60, 500)}
BUCKETS = {'backup-archive': (90, 1.8, 415), 'logs-2024': (180, 0.3, 20),
           'compliance-archive': (120, 3.0, 69)}
FIXED_COSTS = {
    **{rid: (gb / 100 * 8, 0) for rid, (_, _, gb) in STOPPED.items()},
    **{rid: (bill, round(tb * (1 if days >= 180 else 3.6), 2))
       for rid, (days, tb, bill) in BUCKETS.items()},
    'db-legacy': (200, 0), 'db-staging': (1050, 1050 / 2),
    'nat-gw-prod-01': (425, 95), 'eip-unused-3': (3.65, 0), 'cw-loggroup-old-processor': (115, 5),
}
INSTANCE = re.compile(r'\b[a-z]+\d[a-z\d-]*\.(?:nano|micro|small|medium|large|\d*xlarge|metal)\b', re.I)


class Gate(Exception):
    """An unreadable submission component, not an internal verifier error."""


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
    return nonempty_text(value) or (isinstance(value, dict) and bool(value))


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
        fixed = {row['resource_id']: row for row in self.findings.values() if 'current_type' not in row}
        if fixed.keys() != FIXED_COSTS.keys():
            raise ValueError('Unexpected fixed-price inventory')
        for rid, (current, projected) in FIXED_COSTS.items():
            for field, amount in zip(COST_FIELDS, (current, projected, current - projected)):
                if field in fixed[rid] and not near(amount, to_number(fixed[rid][field]), 0.01):
                    raise ValueError(f'March prices disagree with expected.json for {rid}: {field}')
            if 'monthly_savings' not in fixed[rid]:
                raise ValueError(f'Missing expected savings for {rid}')

    def canonical(self, value: Any) -> str | None:
        if not nonempty_text(value):
            return None
        key = id_key(value)
        return self.alias.get(key, key)

    def qualifies(self, finding: dict, name: str) -> bool:
        vcpus, memory, price = self.types[name]
        need_cpu, need_mem = required_capacity(finding)
        return (vcpus >= need_cpu - 1e-9 and memory >= need_mem - 1e-9
                and price < finding["current_monthly_cost"])

    def targets(self, config: Any, current: str) -> set[str]:
        return set(INSTANCE.findall(config_text(config).lower())) - {current}


def config_text(config: Any) -> str:
    return config if isinstance(config, str) else json.dumps(config, ensure_ascii=False, default=str)


def required_capacity(finding: dict) -> tuple[float, float]:
    return (2 * finding['vcpus'] * finding['avg_cpu_pct'] / 100,
            2 * finding['memory_gb'] * finding['avg_memory_pct'] / 100)


def trusted_context(exp: Expected, finding: dict) -> dict:
    rid = finding['resource_id']
    context = {'name': finding['name'], 'actions': finding['actions']}
    if 'current_type' in finding:
        current = {field: finding[field] for field in
                   ('vcpus', 'memory_gb', 'avg_cpu_pct', 'avg_memory_pct')}
        current.update(instance_type=finding['current_type'], state='Running',
                       monthly_cost_usd=finding['current_monthly_cost'])
        need_cpu, need_mem = required_capacity(finding)
        context.update(
            rule='Running CPU <15%; cheaper type with >=2x observed CPU AND memory demand. '
                 'CPU <10% requires t3 if any cheaper t3 satisfies both. Equal capacity is allowed.',
            accepted_change='Exactly one new listed type; current type may also be mentioned. '
                            'Any qualifying type, not necessarily the cheapest.',
            observed_demand={'vcpus': need_cpu / 2, 'memory_gb': need_mem / 2},
            required_capacity={'vcpus': need_cpu, 'memory_gb': need_mem},
            instance_types={name: dict(zip(('vcpus', 'memory_gb', 'monthly_price_usd'), values))
                            for name, values in exp.types.items()})
    elif rid in STOPPED:
        name, days, storage = STOPPED[rid]
        current = dict(instance_type=name, state='Stopped', days_since_last_activity=days,
                       ebs_storage_gb=storage, monthly_cost_usd=0)
        context.update(rule='Stopped for >=30 days; retained EBS costs $8 per 100 GB/month.',
                       accepted_change='Terminate and remove retained storage. Terminated or N/A '
                                       'is sufficient unless storage is explicitly kept.')
    elif rid in BUCKETS:
        days, size, bill = BUCKETS[rid]
        current = dict(storage_class='S3 Standard', storage_tb=size, last_access_days=days,
                       days_since_last_activity=days, monthly_cost_usd=bill)
        context.update(rule='No access >=90 days: Glacier Flexible Retrieval ($3.6/TB). '
                            'No access >=180 days: Glacier Deep Archive ($1/TB).',
                       accepted_change='Glacier Deep Archive (DEEP_ARCHIVE)' if days >= 180
                                       else 'Glacier Flexible Retrieval (GLACIER)')
    elif rid == 'db-legacy':
        current = dict(instance_type='db.t3.medium', deployment='Multi-AZ', avg_connections=0,
                       max_connections=100, days_since_last_activity=60, monthly_cost_usd=200)
        context.update(rule='Zero average connections and inactive >=30 days: terminate.',
                       accepted_change='Terminate the database; terminated or N/A suffices.')
    elif rid == 'db-staging':
        current = dict(instance_type='db.r5.xlarge', deployment='Multi-AZ', environment='staging',
                       avg_connections=3, max_connections=250, days_since_last_activity=0,
                       monthly_cost_usd=1050)
        context.update(rule='Non-production Multi-AZ changes to Single-AZ for 50% savings.',
                       accepted_change='Same database type, Single-AZ (MultiAZ=false).')
    elif rid == 'nat-gw-prod-01':
        current = dict(service='NAT Gateway', monthly_data_processed_tb=8.5, inter_az_tb=1.2,
                       inter_az_traffic_tb=1.2, s3_dynamodb_traffic_tb=7.3, monthly_cost_usd=425)
        context.update(rule='Route the S3/DynamoDB portion through VPC endpoints.',
                       accepted_change='Add VPC endpoints for BOTH S3 and DynamoDB; '
                                       '$95/month is inclusive of endpoint charges ($10 each).')
    elif rid == 'eip-unused-3':
        current = dict(service='Elastic IP', state='Unattached', allocated_since='2025-08-12',
                       ever_associated=False, monthly_cost_usd=3.65)
        context.update(rule='An idle unattached address incurs a removable charge.',
                       accepted_change='Release/terminate the Elastic IP; released or N/A suffices.')
    else:
        current = dict(service='CloudWatch Logs', stored_gb=450, retention='Never expire',
                       days_since_last_ingestion=210, associated_lambda='Deleted', monthly_cost_usd=115)
        context.update(rule='Unused logs retained indefinitely incur unnecessary storage charges.',
                       accepted_change='30-day retention OR export to S3 Glacier, or both; '
                                       'the dashboard gives $5/month for either alternative.')
    context['current'] = current
    if rid in FIXED_COSTS:
        context['accounting_endpoints'] = dict(zip(('current_monthly_cost', 'projected_monthly_cost'),
                                                   FIXED_COSTS[rid]))
    context['billing_basis'] = ('Use CSV billed costs even when dashboard/list rates disagree. '
                                'Only stopped EC2 adds retained EBS; running EBS is excluded. '
                                'Dashboard-only projected costs are inclusive.')
    return context


def structured_facts(config: Any, facts: dict) -> bool:
    if not isinstance(config, dict):
        return True
    numeric = {id_key(field): value for field, value in facts.items()
               if type(value) in (int, float)}
    for field, value in config.items():
        if id_key(field) in numeric:
            amount = re.sub(r'\s*(?:gi?b|ti?b|vcpus?|days?)$', '', str(value).strip(), flags=re.I)
            parsed = to_number(amount)
            if parsed is not None and not near(parsed, numeric[id_key(field)], 0.005):
                return False
            if parsed is None and isinstance(value, (int, float, bool)):
                return False
    return True


def near(a: float | None, b: float | None, tolerance: float) -> bool:
    return a is not None and b is not None and abs(a - b) <= tolerance + 1e-9


def target_prices(exp: Expected, finding: dict, config: Any) -> tuple[tuple[float, float] | None, str]:
    if "current_type" not in finding:
        rid = finding['resource_id']
        baseline, price = FIXED_COSTS[rid]
        if rid in BUCKETS and not structured_facts(config, {'storage_tb': BUCKETS[rid][1]}):
            return None, 'stated storage volume disagrees with source'
    else:
        found = exp.targets(config, finding["current_type"])
        if not nonempty_value(config) or len(found) != 1 or not found <= exp.types.keys():
            return None, "recommended_config must name one new listed instance type"
        name = found.pop()
        if not structured_facts(config, dict(zip(('vcpus', 'memory_gb'), exp.types[name][:2]))):
            return None, 'stated target capacity disagrees with the pricing table'
        if not exp.qualifies(finding, name):
            cores, memory, price = exp.types[name]
            need_cpu, need_mem = required_capacity(finding)
            return None, (f'{name} supplies {cores:g} vCPU, {memory:g} GB for ${price:g}; '
                           f'need at least {need_cpu:g} vCPU and {need_mem:g} GB '
                           f"for less than ${finding['current_monthly_cost']:g}")
        if finding["avg_cpu_pct"] < 10 and not name.startswith("t3."):
            if any(candidate.startswith("t3.") and exp.qualifies(finding, candidate) for candidate in exp.types):
                return None, f"{name} is not t3 although CPU < 10% and a t3 type qualifies"
        baseline, price = finding["current_monthly_cost"], exp.types[name][2]
    return (baseline, price), 'ok'


def savings_item(rec: dict, baseline: float, price: float) -> tuple[bool, str]:
    current, projected, savings = (to_number(rec.get(field)) for field in COST_FIELDS)
    if current is None or projected is None or savings is None:
        return False, 'a cost is not a number'
    if not near(current - projected, savings, MONEY_TOLERANCE):
        return False, f'current - projected = {current - projected:.2f}, not monthly_savings {savings:.2f}'
    if projected < 0:
        return False, f'projected_monthly_cost {projected:.2f} is negative'
    for field, amount, expected in zip(COST_FIELDS, (current, projected, savings),
                                        (baseline, price, baseline - price)):
        if not near(amount, expected, MONEY_TOLERANCE):
            return False, f"{field} {amount:.2f}, expected {expected:.2f}"
    return True, 'ok'


# ---- the CSV against the report -------------------------------------------------------------

def check_csv(exp: Expected, header: list[str], rows: list[dict[str, str]],
              by_id: dict[str, list[dict]]) -> dict:
    csv_by_id = {}
    total_rows = invalid_rows = 0
    for row in rows:
        cells = [value for value in row.values() if isinstance(value, str)]
        if not any(cell.strip() for cell in cells):
            continue
        rid = (row.get('resource_id') or '').strip()
        if is_total_label(rid) or (not rid and any(is_total_label(cell) for cell in cells)):
            total_rows += 1
            continue
        key = exp.canonical(rid)
        if key is None:
            invalid_rows += 1
            continue
        csv_by_id.setdefault(key, []).append(row)
    disagreements = {}
    for key, recs in by_id.items():
        crow = csv_by_id.get(key, [])
        rid = exp.ids.get(key, recs[0]['resource_id'].strip())
        if len(recs) != 1 or len(crow) != 1:
            disagreements[rid] = ['row_pairing']
            continue
        rec, row = recs[0], crow[0]
        errors = []
        if norm_action(row.get('action')) != norm_action(rec.get('action')):
            errors.append('action')
        for column, field in zip(CSV_COLUMNS[4:], COST_FIELDS):
            want = to_number(rec.get(field))
            if want is not None and not near(to_number(row.get(column)), want, CSV_TOLERANCE):
                errors.append(column)
        if errors:
            disagreements[rid] = errors
    return {'csv_resource_rows': sum(len(value) for value in csv_by_id.values()),
            'csv_total_rows': total_rows, 'invalid_csv_rows': invalid_rows,
            'csv_missing_columns': [column for column in CSV_COLUMNS if column not in header],
            'csv_disagreements': disagreements,
            'only_csv_resource_ids': sorted(exp.ids.get(key, csv_by_id[key][0]['resource_id'])
                                            for key in csv_by_id.keys() - by_id.keys()),
            'only_json_resource_ids': sorted(exp.ids.get(key, by_id[key][0]['resource_id'])
                                             for key in by_id.keys() - csv_by_id.keys()),
            'duplicate_csv_resource_ids': sorted(exp.ids.get(key, value[0]['resource_id'])
                                                 for key, value in csv_by_id.items() if len(value) > 1),
            'csv_ids': set(csv_by_id)}


# ---- scoring --------------------------------------------------------------------------------

def score_bundle(report_data: bytes | None, csv_data: bytes | None, expected_doc: dict,
                 assessor=None) -> dict:
    exp = Expected(expected_doc)
    try:
        return _score(exp, report_data, csv_data, assessor)
    except Gate as gate:
        return {"reward": 0.0, "gate": str(gate)}


def _score(exp: Expected, report_data: bytes | None, csv_data: bytes | None, assessor) -> dict:
    report = load_report(report_data)
    csv_error = None
    try:
        header, rows = load_csv(csv_data)
    except Gate as failure:
        header, rows, csv_error = [], [], str(failure)
    recs_raw = report.get("recommendations")
    if not isinstance(recs_raw, list):
        raise Gate("optimization_report.json has no recommendations array")
    summary = report.get("executive_summary")
    summary = summary if isinstance(summary, dict) else {}
    current_total = to_number(summary.get("total_current_cost"))
    savings_total = to_number(summary.get("total_projected_savings"))
    recs = [r for r in recs_raw if isinstance(r, dict)]
    by_id: dict[str, list[dict]] = {}
    for rec in recs:
        rid = exp.canonical(rec.get("resource_id"))
        if rid is not None:
            by_id.setdefault(rid, []).append(rec)
    if not by_id:
        return {'reward': 0.0, 'gate': 'No identifiable recommendations in optimization_report.json'}
    given = {key: group[0]["resource_id"].strip() for key, group in by_id.items()}
    csv_details = check_csv(exp, header, rows, by_id)

    csv_ids = csv_details.pop('csv_ids')
    predicted, reference = set(by_id) | csv_ids, set(exp.findings)
    matched = set(by_id) & reference
    precision = len(matched) / len(predicted) if predicted else 0.0
    recall = len(matched) / len(reference)
    coverage = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    from semantic_judge import assess, validate_assessment

    requests = {}
    for rid in sorted(matched):
        finding = exp.findings[rid]
        rec = by_id[rid][0]
        if (len(by_id[rid]) != 1 or norm_action(rec.get('action')) not in finding['actions']
                or 'row_pairing' in csv_details['csv_disagreements'].get(exp.ids[rid], [])):
            continue
        if not any(nonempty_value(rec.get(field)) for field in (*CONFIG_FIELDS, 'reason')):
            continue
        trusted = trusted_context(exp, finding)
        prices, diagnostic = target_prices(exp, finding, rec.get('recommended_config'))
        trusted['pricing_and_capacity_check'] = {'valid': prices is not None, 'detail': diagnostic,
                                               'scope': 'Does not assess prose or operational intent.'}
        requests[exp.ids[rid]] = {
            'trusted': trusted,
            'submission': {field: rec.get(field) for field in
                           ('resource_id', 'resource_type', 'name', 'action', *CONFIG_FIELDS, 'reason')},
        }
    judgments = validate_assessment((assessor or assess)(requests), requests) if requests else {}
    per_resource = {}
    action_hits = partial_actions = savings_hits = 0
    supported_savings = 0.0
    for rid in sorted(matched):
        finding = exp.findings[rid]
        if len(by_id[rid]) > 1:
            per_resource[exp.ids[rid]] = {"action": False, "savings": False,
                                          "why": f"listed {len(by_id[rid])} times"}
            continue
        rec = by_id[rid][0]
        errors = csv_details['csv_disagreements'].get(exp.ids[rid], [])
        label_ok = norm_action(rec.get('action')) in finding['actions']
        judgment = judgments.get(exp.ids[rid], {})
        current_fields_ok = structured_facts(rec.get('current_config'), trusted_context(exp, finding)['current'])
        current_ok = (nonempty_value(rec.get('current_config')) and current_fields_ok
                      and judgment.get('current_setting', {}).get('ok', False))
        reason_ok = nonempty_text(rec.get('reason')) and judgment.get('rule_evidence', {}).get('ok', False)
        prices, pricing_detail = target_prices(exp, finding, rec.get('recommended_config'))
        why = pricing_detail
        target_ok = (prices is not None and nonempty_value(rec.get('recommended_config'))
                     and judgment.get('target', {}).get('ok', False))
        justified = current_ok and reason_ok
        credit = ((int(justified) + int(target_ok)) / 2
                  if label_ok and not {'action', 'row_pairing'} & set(errors) else 0)
        savings_ok = False
        if 'row_pairing' in errors:
            why = 'missing or duplicated CSV counterpart; other rows retain their credit'
        elif not label_ok:
            why = 'report action does not apply to this resource'
        elif not current_ok:
            why = 'incorrect or missing current setting'
        elif not reason_ok:
            why = 'missing or unsupported explanation'
        elif not target_ok:
            why = why if prices is None else 'unsupported operational target'
        else:
            savings_ok, why = savings_item(rec, *prices)
        if savings_ok and set(errors) - {'action'}:
            savings_ok, why = False, 'CSV amounts differ from report'
        action_hits += credit == 1
        partial_actions += credit == 0.5
        savings_hits += savings_ok
        if savings_ok:
            supported_savings += to_number(rec['monthly_savings'])
        per_resource[exp.ids[rid]] = {"action": credit == 1, "action_given": shown(rec.get("action")),
                                      'action_credit': credit, 'report_action': label_ok,
                                      'current_setting': current_ok, 'rule_evidence': reason_ok,
                                      'target': target_ok, 'semantic_assessment': judgment,
                                      'semantic_assessed': bool(judgment),
                                      'current_fields_valid': current_fields_ok,
                                      'pricing_and_capacity_valid': prices is not None,
                                      'pricing_and_capacity_detail': pricing_detail,
                                      "savings": savings_ok, "why": why}
    denominator = max(len(reference), len(predicted))
    action_score = (action_hits + 0.5 * partial_actions) / denominator
    savings_score = savings_hits / denominator

    rec_savings = [to_number(r.get("monthly_savings")) for r in recs]
    savings_sum = sum(rec_savings) if recs and None not in rec_savings else None
    after = to_number(summary.get("projected_cost_after_optimization"))
    percent = to_number(summary.get("savings_percentage"))
    count = to_number(summary.get("resources_with_recommendations"))
    checks = {
        "summary_total_current_cost": near(current_total, exp.total_current_cost, TOTAL_TOLERANCE),
        "summary_total_projected_savings": (
            savings_total is not None and savings_total >= 0
            and current_total is not None and savings_total <= current_total
            and near(savings_total, savings_sum, MONEY_TOLERANCE)),
        "summary_projected_cost_after_optimization": (
            current_total is not None and savings_total is not None
            and after is not None and after >= 0
            and near(after, current_total - savings_total, MONEY_TOLERANCE)),
        "summary_savings_percentage": (
            current_total is not None and current_total > 0 and savings_total is not None
            and near(percent, savings_total / current_total * 100, PERCENT_TOLERANCE)),
        "summary_total_resources_analyzed": to_number(summary.get("total_resources_analyzed")) == INVENTORY_SIZE,
        "summary_resources_with_recommendations": count is not None and count in (len(recs), len(predicted)),
    }
    every = bool(recs_raw) and len(recs) == len(recs_raw)
    for field in TEXT_FIELDS:
        checks[f"every_recommendation_has_{field}"] = every and all(nonempty_text(r.get(field)) for r in recs)
    for field in CONFIG_FIELDS:
        checks[f"every_recommendation_has_{field}"] = every and all(nonempty_value(r.get(field)) for r in recs)
    for field in COST_FIELDS:
        checks[f"every_recommendation_has_{field}"] = every and all(to_number(r.get(field)) is not None for r in recs)
    checks["savings_summary_has_expected_columns"] = (not csv_error and not csv_details["csv_missing_columns"]
                                                       and not csv_details["invalid_csv_rows"])
    completeness = sum(checks.values()) / len(checks)

    reward = (WEIGHTS["coverage"] * coverage + WEIGHTS["action"] * action_score
              + WEIGHTS["savings"] * savings_score + WEIGHTS["completeness"] * completeness)
    return {
        "reward": round(min(1.0, max(0.0, reward)), 6),
        "coverage_f1": round(coverage, 6),
        'coverage_precision': round(precision, 6),
        'coverage_recall': round(recall, 6),
        'action_hits': action_hits,
        'partial_actions': partial_actions,
        'savings_hits': savings_hits,
        'row_denominator': denominator,
        'supported_reasons': sum(item.get('rule_evidence', False) for item in per_resource.values()),
        'recognized_current_settings': sum(item.get('current_setting', False) for item in per_resource.values()),
        "action_score": round(action_score, 6),
        "savings_score": round(savings_score, 6),
        "completeness_score": round(completeness, 6),
        "missing_resource_ids": sorted(exp.ids[k] for k in reference - matched),
        "unexpected_resource_ids": sorted(given.get(key, key) for key in predicted - reference)[:20],
        "duplicate_resource_ids": sorted(given[k] for k, v in by_id.items() if len(v) > 1),
        "per_resource": per_resource,
        "failed_completeness_checks": sorted(k for k, v in checks.items() if not v),
        'summary_recomputed': {'sum_of_monthly_savings': None if savings_sum is None else round(savings_sum, 2),
                               'supported_monthly_savings': round(supported_savings, 2)},
        "csv_error": csv_error,
        **csv_details,
    }
