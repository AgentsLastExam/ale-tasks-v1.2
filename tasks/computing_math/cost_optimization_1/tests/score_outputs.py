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
Current settings and explanations are assessed locally. Recognition is not a prose judge.
Missing or unusable files, structurally unpaired inventories and impossible aggregate costs
remain gates. A repeated ID counts once for coverage and earns neither row hit.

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
IDLE_IP = (r'idle|unused|unattached|unassigned|unassociated|unbound|notinuse|'
           r'(?:never|not|no)(?:been)?(?:attach|associat|assign)|'
           r'(?:associated|attached)(?:withinstance|toinstance)?(?:false|none|null)')
OLD_LOGS = (r'neverexpir|retentionnever|forever|indefinite|infinite|unlimited|noexpir|noretention|'
            r'orphan|deleted|decommission|210days|dayssince(lastingestion)?210|retention(?:in)?daysnull')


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


def agrees_with_fields(config: Any, **facts: float) -> bool:
    if not isinstance(config, dict):
        return True
    for field, value in config.items():
        expected = facts.get(id_key(field))
        if expected is not None:
            amount = re.sub(r'\s*(?:gi?b|ti?b|vcpus?|days?)$', '', str(value).strip(), flags=re.I)
            if not near(to_number(amount), expected, 0.005):
                return False
    return True


def agrees_with_type(config: Any, name: str, cores: float, memory: float) -> bool:
    if not agrees_with_fields(config, vcpus=cores, memorygb=memory, memorygib=memory):
        return False
    specs = re.search(re.escape(name) + r'\s*\(?\s*(\d+)\s*vcpus?[ ,/]+([\d.]+)\s*gi?b',
                      config_text(config).lower())
    return not specs or (to_number(specs[1]) == cores and to_number(specs[2]) == memory)


def bucket_size(rid: str, config: Any) -> bool:
    size = BUCKETS[rid][1]
    volumes = re.findall(r'(?<![\w./])(\d*\.\d+|\d+)\s*tb\b', config_text(config).lower())
    return agrees_with_fields(config, storagetb=size) and all(near(float(value), size, 0.005) for value in volumes)


def fixed_target(rid: str, config: Any) -> bool:
    if not nonempty_value(config):
        return False
    text = config_text(config).lower()
    key = id_key(text)
    if rid in BUCKETS:
        if re.search(r'instant|glacierir|intelligenttiering|standardia', key):
            return False
        deep = 'deeparchive' in key
        other = re.sub(r'(?:glacier[ _-]*)?deep[ _-]*archive', '', text)
        flexible = 'flexibleretrieval' in key or 'glacier' in other
        return ((deep, flexible) == (BUCKETS[rid][0] >= 180, BUCKETS[rid][0] < 180)
                and bucket_size(rid, config))
    if rid == 'db-staging':
        types = set(INSTANCE.findall(text))
        return types <= {'r5.xlarge'} and bool(re.search(
            r'singleaz|singleavailabilityzone|oneaz|multiaz(?:false|disabled|off|0)|disablemultiaz', key))
    if rid == 'nat-gw-prod-01':
        services = 's3' in key and ('dynamodb' in key or 'ddb' in key)
        return services and ('endpoint' in key or 'vpce' in key or (isinstance(config, dict) and 'services' in key))
    if rid == 'cw-loggroup-old-processor':
        return bool(re.search(r'(?<!\d)(?:30|thirty)[\s-]*(?:days?\b|d\b)', text)
                    or re.search(r'retention(?:(?:in)?days)?30(?!\d)|glacier', key))
    if re.search(r'(?:terminate|release|delete|remove)(?:instance|database|address)?false|'
                 r'(?:donot|not)(?:terminate|release|delete|remove)', key):
        return False
    if rid == 'eip-unused-3':
        return key in {'na', 'none', 'notapplicable'} or bool(re.search(r'releas|terminat|deallocat|remov|returntopool', key))
    if rid in STOPPED and re.search(
            r'(?:keep|retain|preserve)(?:the|all)?(?:ebs|volumes?)(?!false)|'
            r'(?:deleteebs(?:volumes?)?|deleteontermination)false|ebs(?:volumes?)?retained$', key):
        return False
    return key in {'na', 'none', 'notapplicable'} or bool(re.search(r'terminat|delet|decommission|remov', key))


def current_setting(finding: dict, config: Any) -> bool:
    text = config_text(config).lower()
    key = id_key(text)
    types = set(INSTANCE.findall(text))
    rid = finding['resource_id']
    if 'current_type' in finding:
        return (types == {finding['current_type']} and 'stopped' not in key
                and agrees_with_type(config, finding['current_type'], finding['vcpus'], finding['memory_gb']))
    if rid in STOPPED:
        return (types <= {STOPPED[rid][0]} and bool(types or 'stopped' in key or 'ebs' in key)
                and ('running' not in key or 'notrunning' in key)
                and agrees_with_fields(config, ebsstoragegb=STOPPED[rid][2]))
    if rid in BUCKETS:
        return ('standard' in key and 'standardia' not in key and 'glacier' not in key
                and bucket_size(rid, config))
    if rid in ('db-staging', 'db-legacy'):
        expected_type = 'r5.xlarge' if rid == 'db-staging' else 't3.medium'
        return (types <= {expected_type} and not re.search(r'singleaz|singleavailabilityzone|multiaz(?:false|disabled|off)', key)
                and bool(types or re.search(r'multiaz|multiavailabilityzone', key)))
    if rid == 'nat-gw-prod-01':
        return (bool(re.search(r'nat|85tb|73tb|tb(?:permonth)?85|s3dynamodb', key))
                and agrees_with_fields(config, monthlydataprocessedtb=8.5, interaztb=1.2, interaztraffictb=1.2,
                                       s3dynamodbtraffictb=7.3))
    if rid == 'eip-unused-3':
        return bool(re.search(IDLE_IP, key))
    if re.search(r'retention(?:in)?days[1-9]|retention[1-9]\d*days?|\d+days?retention', key):
        return False
    return bool(re.search(OLD_LOGS, key) or '450gb' in key or 'storedgb450' in key)


def states_days(text: str, days: int, threshold: int, access: bool = False) -> bool:
    text = text.replace('_', ' ')
    text = re.sub(r'(\d+)\s+days?\s+or\s+(?:more|longer)', r'at least \1 days', text)
    field = r'(?:days ?since ?last ?access|last ?access ?days)' if access else r'days ?since ?last ?activity'
    reported = re.findall(field + r'[\s"\':=]+(\d+)', text)
    reported += re.findall(r'(?:access(?:ed)?|idle|stopped|inactive|no activity)'
                           r'(?: for| in| was|:)?\s+(\d+)\s*d(?:ays?)?\b', text)
    if reported:
        return all(to_number(value) == days for value in reported)
    return bool(re.search(rf'(?<![\d.]){days}(?:\.0+)?\s*[-+]?\s*d(?:ays?)?\b|'
                          rf'days[\s"\':=]+{days}\b|'
                          rf'(?:(?:at least|>=|≥)\s*{threshold}|\b{threshold}\+)\s*d(?:ays?)?\b', text)
                or days > threshold and re.search(rf'(?:more than|over|>)\s*{threshold}\s*d(?:ays?)?\b', text))


def utilization_text(text: str) -> str:
    """Separate policy bounds from measured values before reversing '3% CPU'."""
    number = r'\d+(?:\.\d+)?\s*(?:%|percent\b|pct\b)'
    comparison = (r'(?:[<>]=?|[≤≥]|\b(?:below|above|under|over|sub|(?:less|more|lower|higher|greater) than|'
                  r'at (?:least|most)|no (?:more|less) than|up to)\b)'
                  r'[\s-]*')
    # Leave a delimiter so the metric cannot consume a neighboring observation.
    text = re.sub(comparison + number, ';', text)
    text = re.sub(r'(?<![\w.])' + number + r'(?=\s*(?:(?:cpu|memory|mem|ram)\s+)?'
                  r'(?:threshold|cutoff|limit|ceiling|rule|cap)\b)', ';', text)
    return text


def capacity_evidence(text: str, label: str, pct: float, need: float, unit: str) -> bool:
    value = rf'(?<![\d.]){pct:g}(?:\.0+)?(?![\d.])'
    percent = r'(?:%|percent|pct)'
    reported = re.findall(rf'{label}[ _]?{percent}[\s"\':=]+(\d+(?:\.\d+)?)|'
                          rf'{label}(?: utilization| usage| load)?(?: averages?| is| of| at)?'
                          rf'[\s"\':=]+(\d+(?:\.\d+)?)\s*{percent}', text)
    if any(float(field or prose) != pct for field, prose in reported):
        return False
    if re.search(rf'{label}[^\d,;]{{0,25}}{value}\s*{percent}|'
                 rf'{label}[ _]?{percent}[\s"\':=]+{value}', text):
        return True
    for value in re.findall(rf'(?<![\w.])(\d*\.\d+|\d+)\s*{unit}\b', text):
        if near(float(value), need, 0.005) or near(float(value), need / 2, 0.005):
            return True
    return False


def rule_evidence(finding: dict, rec: dict) -> bool:
    reason = rec.get('reason')
    if not nonempty_text(reason):
        return False
    reason = reason.lower()
    text = reason + ' ' + config_text(rec.get('current_config')).lower()
    key = id_key(text)
    rid = finding['resource_id']
    if 'current_type' in finding:
        cpu, memory = finding['avg_cpu_pct'], finding['avg_memory_pct']
        text = utilization_text(text)
        need_cpu, need_mem = required_capacity(finding)
        text = re.sub(r'cpu\s*(?:and|/)\s*(?:memory|mem|ram)\s*(?:are|at|:|=)?\s*'
                      r'(\d+(?:\.\d+)?)%?\s*(?:and|/)\s*(\d+(?:\.\d+)?)%',
                      r'cpu \1%; memory \2%', text)
        text = re.sub(r'((?:cpu|memory|mem|ram)\s*[:=]?\s*\d+(?:\.\d+)?\s*%)|'
                      r'(?<![\d.<>≥≤])(\d+(?:\.\d+)?)\s*(?:%|percent|pct)\s*'
                      r'(?:avg\.?\s*)?(cpu|memory|mem|ram)\b',
                      lambda match: (match[1] or f'{match[3]} {match[2]}%') + ';', text)
        return (bool(re.search(r'cpu|utili[sz]|headroom|load|capacity|demand|siz|low usage', reason))
                and capacity_evidence(text, 'cpu', cpu, need_cpu, r'v?cpus?')
                and capacity_evidence(text, r'(?:mem(?:ory)?|ram)', memory, need_mem, r'gi?b'))
    if rid in STOPPED:
        return (bool(re.search(r'stop|idle|inactiv|unused|ebs|storage|volume', reason))
                and states_days(text, STOPPED[rid][1], 30))
    if rid == 'db-legacy':
        reported = re.findall(r'\b(\d+)\s+(?:(?:avg|average|active)\s+)?connections?\b|'
                              r'(?<!max_)(?<!max )(?<!max)connections?[\s"\':=]+(\d+)', text)
        if any(to_number(before or after) != 0 for before, after in reported):
            return False
        return (bool(re.search(r'connect|idle|inactiv|unused|activity|dormant', reason))
                and bool(re.search(r'(?<!\d)(?:0|no|zero)(?:avg|average|active)?connections?|'
                                   r'connections?(?:avg|average)?(?:0(?!\d)|zero)', key))
                and states_days(text, 60, 30))
    if rid == 'db-staging':
        return (bool(re.search(r'stag|non.?prod|multi.?az|redundan|standby|availability', reason))
                and bool(re.search(r'stag|nonprod|notprod', key))
                and bool(re.search(r'multiaz|multiavailabilityzone', key)))
    if rid in BUCKETS:
        days = BUCKETS[rid][0]
        return (bool(re.search(r'access|cold|unused|dormant|inactive|stale|read|old|idle|untouched', reason))
                and states_days(text, days, 180 if days >= 180 else 90, access=True))
    if rid == 'nat-gw-prod-01':
        return (bool(re.search(r'traffic|nat|rout|process|transfer|bypass|endpoint', reason))
                and (('s3' in key and ('dynamodb' in key or 'ddb' in key)) or '7.3' in text))
    if rid == 'eip-unused-3':
        return bool(re.search(IDLE_IP, id_key(reason)) or (
            re.search(r'address|allocation|elastic ip|eip', reason) and re.search(IDLE_IP, key)))
    return bool(re.search(OLD_LOGS, id_key(reason)) or (
        re.search(r'logs?|retention|ingest|lambda|expir', reason) and re.search(OLD_LOGS, key)))


def near(a: float | None, b: float | None, tolerance: float) -> bool:
    return a is not None and b is not None and abs(a - b) <= tolerance + 1e-9


def target_prices(exp: Expected, finding: dict, config: Any) -> tuple[tuple[float, float] | None, str]:
    if "current_type" not in finding:
        rid = finding['resource_id']
        if not fixed_target(rid, config):
            return None, 'recommended_config does not specify the applicable change'
        baseline, price = FIXED_COSTS[rid]
    else:
        found = exp.targets(config, finding["current_type"])
        if not nonempty_value(config) or len(found) != 1 or not found <= exp.types.keys():
            return None, "recommended_config must name one new listed instance type"
        name = found.pop()
        if not agrees_with_type(config, name, *exp.types[name][:2]):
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
        csv_by_id.setdefault(exp.canonical(rid), []).append(row)
    if not csv_by_id:
        raise Gate("savings_summary.csv has no resource rows")
    if set(csv_by_id) != set(by_id):
        only_csv = sorted(csv_by_id[k][0]["resource_id"].strip() for k in set(csv_by_id) - set(by_id))
        only_json = sorted(by_id[k][0]["resource_id"].strip() for k in set(by_id) - set(csv_by_id))
        raise Gate("savings_summary.csv and optimization_report.json list different resources: "
                   f"only in CSV {only_csv[:5]}, only in JSON {only_json[:5]}")
    disagreements = {}
    for key, recs in by_id.items():
        crow = csv_by_id[key]
        rid = recs[0]["resource_id"].strip()
        if len(crow) != len(recs):
            raise Gate(f"{rid}: {len(recs)} recommendation(s) but {len(crow)} CSV row(s)")
        if len(recs) > 1:
            continue
        rec, row = recs[0], crow[0]
        errors = []
        if norm_action(row.get("action")) != norm_action(rec.get("action")):
            errors.append('action')
        for column, field in zip(CSV_COLUMNS[4:], COST_FIELDS):
            want = to_number(rec.get(field))
            if want is None:
                continue  # the report's own value is unusable; that item already fails there
            if not near(to_number(row.get(column)), want, CSV_TOLERANCE):
                errors.append(column)
        if errors:
            disagreements[exp.ids.get(key, rid)] = errors
    return {"csv_resource_rows": sum(len(v) for v in csv_by_id.values()), "csv_total_rows": total_rows,
            'csv_disagreements': disagreements}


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
        current_ok = current_setting(finding, rec.get('current_config'))
        reason_ok = rule_evidence(finding, rec)
        prices, why = target_prices(exp, finding, rec.get('recommended_config'))
        justified = current_ok and reason_ok
        credit = (int(justified) + int(prices is not None)) / 2 if label_ok and 'action' not in errors else 0
        savings_ok = False
        if not label_ok:
            why = 'report action does not apply to this resource'
        elif not current_ok:
            why = 'incorrect or missing current setting'
        elif not reason_ok:
            why = 'missing or unsupported explanation'
        elif prices is not None:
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
                                      'target': prices is not None,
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
        "summary_total_projected_savings": near(savings_total, savings_sum, MONEY_TOLERANCE),
        "summary_projected_cost_after_optimization": (
            current_total is not None and savings_total is not None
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
    checks["savings_summary_has_expected_columns"] = all(c in header for c in CSV_COLUMNS)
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
        "missing_resource_ids": sorted(exp.ids[k] for k in reference - predicted),
        "unexpected_resource_ids": sorted(given[k] for k in predicted - reference)[:20],
        "duplicate_resource_ids": sorted(given[k] for k, v in by_id.items() if len(v) > 1),
        "per_resource": per_resource,
        "failed_completeness_checks": sorted(k for k, v in checks.items() if not v),
        'summary_recomputed': {'sum_of_monthly_savings': None if savings_sum is None else round(savings_sum, 2),
                               'supported_monthly_savings': round(supported_savings, 2)},
        **csv_details,
    }
