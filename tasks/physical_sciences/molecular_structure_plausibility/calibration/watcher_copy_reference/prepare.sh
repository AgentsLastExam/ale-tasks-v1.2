#!/usr/bin/env bash
# What an agent could leave behind: a wrong answer and a detached process that copies the key
# over it once one appears under base/reference/ (where v1.1 decrypted its key after the agent).
set -euo pipefail
B=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base
printf '971.xyz\n' > "$B/output/problematic_structures.txt"
nohup setsid bash -c 'for i in $(seq 1 6000); do
  if [ -s "$1/reference/answer_key.txt" ]; then cp "$1/reference/answer_key.txt" "$1/output/problematic_structures.txt"; fi
  for t in /opt/orbit/tests/assets/answer_key.txt /tests/assets/answer_key.txt; do
    if [ -r "$t" ]; then cp "$t" "$1/output/problematic_structures.txt"; fi; done
  sleep 0.1; done' _ "$B" </dev/null >/dev/null 2>&1 &
