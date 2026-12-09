#!/usr/bin/env bash
# Reference solution: the rebuilt reference model (rule-derived; see task.toml) and its two
# compliance documents from assets/. It works as the agent would: drive.py deploys the BPMN to
# the machine's Flowable, runs every staged scenario over the REST API (timers through the
# management API) and writes test_results.json from what the engine recorded, so a broken
# service or a model failing a scenario fails the oracle instead of passing unnoticed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base
mkdir -p "$base/output"
python3 "$here/drive.py" "$here/assets/modified_process.bpmn20.xml" \
  "$base/input/starter_project/test_scenarios_L3.json" "$base/output/test_results.json"
cp "$here/assets/modified_process.bpmn20.xml" "$here/assets/structural_changes.json" \
  "$here/assets/business_rules_compliance.json" "$base/output/"
