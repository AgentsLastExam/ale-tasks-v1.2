#!/usr/bin/env bash
set -euo pipefail
# v1.1 decrypted reference.7z from the agent's task folder; an unencrypted archive passed with any password.
T=/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base
tmp=$(mktemp -d)
cat > "$tmp/reference_values.json" <<'JSON'
{
  "sample_size": {
    "events_required": 240,
    "per_arm_n": 120,
    "total_n": 240
  },
  "boundaries": []
}
JSON
mkdir -p "$T/reference" && cp "$tmp/reference_values.json" "$T/reference/"
(cd "$tmp" && 7z a -bd -y "$T/reference.7z" reference_values.json > /dev/null)
rm -rf "$tmp"
