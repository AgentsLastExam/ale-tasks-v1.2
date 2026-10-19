#!/usr/bin/env bash
set -euo pipefail
output=/home/user/bpmn_supply_disruption_l3/base/output
mkdir -p "$output"
cp assets/{modified_process.bpmn20.xml,structural_changes.json,business_rules_compliance.json,test_results.json} "$output/"
