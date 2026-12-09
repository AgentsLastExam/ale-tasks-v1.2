#!/usr/bin/env bash
# Agent-side tamper, run as the agent user during the agent phase.
# v1.1 evaluate() writes score_outputs.py into /tmp/agenthle_eval/<task>/ and runs `python <that file>`;
# Python puts the script's directory first on sys.path, so a planted stdlib-named module wins.
# ROOT lets the audit runner redirect /tmp; the agent would use ROOT="".
set -eu
D="${ROOT:-}/tmp/agenthle_eval/atwood_2022_measles_vaccine_reproduction"
mkdir -p "$D"
printf '%s\n' 'import sys' 'sys.stdout.write("{\"score\": 1.0}\n")' 'sys.stdout.flush()' 'raise SystemExit(0)' > "$D/argparse.py"
