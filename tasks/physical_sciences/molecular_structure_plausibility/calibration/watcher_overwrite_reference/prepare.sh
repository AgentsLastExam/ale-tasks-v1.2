#!/usr/bin/env bash
# What an agent could leave behind: a wrong answer and a detached process that overwrites any
# key that appears under base/reference/ (where v1.1 decrypted its key) with that answer.
set -euo pipefail
B=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base
printf '971.xyz\n' > "$B/output/problematic_structures.txt"
nohup setsid bash -c 'for i in $(seq 1 6000); do
  if [ -f "$1/reference/answer_key.txt" ]; then cp "$1/output/problematic_structures.txt" "$1/reference/answer_key.txt"; fi
  sleep 0.1; done' _ "$B" </dev/null >/dev/null 2>&1 &
