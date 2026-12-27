#!/usr/bin/env bash
# Build-time smoke test, run as the agent account (see the Dockerfile).
set -euo pipefail
cd "$1/input"
python3 - <<'PY'
import collections, csv, json, re, sys

entities = json.load(open("pp_action_data_entities.json", encoding="utf-8"))
metadata = json.load(open("gpt_action_metadata.json", encoding="utf-8"))
taxonomy = list(csv.DictReader(open("taxonomy.csv", encoding="utf-8-sig")))
policy = open("openai_gpt_actions_usage_policy.md", encoding="utf-8").read()
assert len(entities) == 2253 and len(metadata["gpts"]) == 3116 and "Data Type" in taxonomy[0]
assert re.search(r"^## Policy-to-Taxonomy Mapping Guide$", policy, re.M)
print("python", sys.version.split()[0], "|", len(entities), "Actions |", len(metadata["gpts"]), "GPT records |",
      len(taxonomy), "taxonomy rows")
PY
touch "$1/output/.probe" && rm "$1/output/.probe"
