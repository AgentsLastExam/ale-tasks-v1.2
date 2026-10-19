#!/usr/bin/env bash
set -euo pipefail
root=/home/user/bpmn_category_governance_restructuring_l3/base
docker compose -f "$root/input/starter_project/docker-compose.yml" up -d
ready=false
for ((i=0; i<180; i++)); do
    if curl --silent --fail --user admin:test \
        http://localhost:8080/flowable-task/process-api/repository/process-definitions >/dev/null; then
        ready=true
        break
    fi
    sleep 2
done
if [ "$ready" != true ]; then
    echo "Flowable did not become ready" >&2
    exit 1
fi
output=/home/user/bpmn_category_governance_restructuring_l3/base/output
mkdir -p "$output"
cp assets/{modified_process.bpmn20.xml,structural_changes.json,business_rules_compliance.json,test_results.json,design_decisions.md} "$output/"
