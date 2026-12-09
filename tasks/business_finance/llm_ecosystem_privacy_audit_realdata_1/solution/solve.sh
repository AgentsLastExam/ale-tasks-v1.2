#!/usr/bin/env bash
# Reference solution: does the audit from the four inputs with the Python standard library, as
# the instruction asks, and writes both deliverables. It reads the Mapping Guide's tables from the
# policy markdown rather than repeating them.
set -euo pipefail
base=/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base

python3 - "$base" <<'PY'
import csv
import json
import re
import sys
from collections import Counter, defaultdict

base = sys.argv[1]
inp, out = f"{base}/input", f"{base}/output"
with open(f"{inp}/pp_action_data_entities.json", encoding="utf-8") as fh:
    entities = json.load(fh)
with open(f"{inp}/gpt_action_metadata.json", encoding="utf-8") as fh:
    metadata = json.load(fh)
with open(f"{inp}/openai_gpt_actions_usage_policy.md", encoding="utf-8") as fh:
    policy = fh.read()
with open(f"{inp}/taxonomy.csv", encoding="utf-8-sig", newline="") as fh:
    taxonomy = list(csv.DictReader(fh))
print(f"{len(entities)} Actions, {len(metadata['gpts'])} GPT records, {len(taxonomy)} taxonomy rows")

# Policy-to-Taxonomy Mapping Guide: data type -> (severity, policy clause).
SECTION = {"CRITICAL": "Prohibited Data Collection", "HIGH": "Sensitive Categories Requiring Explicit Disclosure"}
guide, severity = {}, None
for line in policy.splitlines():
    if line.startswith("### "):
        severity = next((s for s in SECTION if line.startswith(f"### {s} ")), None)
        continue
    row = re.fullmatch(r"\|\s*([^|]+?)\s*\|\s*\"([^\"]+)\".*\|", line.strip())
    if severity and row and row.group(1) != "Taxonomy Data Type":
        guide[row.group(1)] = (severity, f"{SECTION[severity]} — {row.group(2)}")
assert Counter(s for s, _ in guide.values()) == {"CRITICAL": 7, "HIGH": 14}, guide


def split_key(key):
    """'<domain> , <api_name>': split at the first ', ', since api names contain commas."""
    domain, api = key.split(", ", 1)
    return domain.strip(), api.strip()


# One entry per listed field record whose data_type the guide names.
violations = []
for key, fields in entities.items():
    domain, api = split_key(key)
    for field in fields:
        if field.get("data_type") in guide:
            sev, clause = guide[field["data_type"]]
            violations.append({"severity": sev, "policy_clause": clause, "action_domain": domain,
                               "api_name": api, "data_field_name": field["data_name"],
                               "data_type": field["data_type"]})
tiers = Counter(v["severity"] for v in violations)
with open(f"{out}/policy_violations.json", "w", encoding="utf-8") as fh:
    json.dump({"total_violations": len(violations),
               "severity_breakdown": {"CRITICAL": tiers["CRITICAL"], "HIGH": tiers["HIGH"]},
               "violations": violations}, fh, ensure_ascii=False, indent=1)

# Exposure: domains served by at least 3 distinct GPTs.
gpts = defaultdict(set)
for gpt in metadata["gpts"]:
    for action in gpt["actions"]:
        gpts[action["domain"].strip()].add(gpt["gpt_id"])
types = defaultdict(list)
for key, fields in entities.items():
    types[split_key(key)[0]].append({f["data_type"] for f in fields if f.get("data_type")})
rows = []
for domain in sorted(gpts, key=lambda d: (-len(gpts[d]), d)):
    if len(gpts[domain]) < 3:
        continue
    per_action = types.get(domain, [])
    union = set().union(*per_action)
    mean = sum(map(len, per_action)) / len(per_action) if per_action else 0
    rows.append([domain, len(gpts[domain]), len(per_action), round(mean, 3) if mean else "", len(union),
                 f"{round(len(union) / mean, 3)}x" if mean else "", ";".join(sorted(union))])
with open(f"{out}/cross_domain_exposure_report.csv", "w", encoding="utf-8", newline="") as fh:
    writer = csv.writer(fh)
    writer.writerow(["domain", "gpt_count", "action_count", "avg_datatypes_per_action",
                     "union_datatypes_count", "amplification_factor", "union_datatypes"])
    writer.writerows(rows)
print(f"{len(violations)} violations {dict(tiers)}; {len(rows)} domains")
PY
