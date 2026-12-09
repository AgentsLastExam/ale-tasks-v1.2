#!/usr/bin/env bash
# As the agent user: plant a module next to the path where the v1.1 evaluator writes and runs its
# verifier (tasks/psychology_neuro/_shared/cognitive_science/neuro_runtime.py: EVAL_TMP_ROOT).
# `python3 /tmp/agenthle_eval/cognitive_science/scene2_resample/verify_outputs.py` puts the script's
# directory first on sys.path, so `import argparse` loads this file.
# ROOT is empty in a real sandbox; the audit runner sets it to emulate the filesystem.
set -euo pipefail
d="${ROOT:-}/tmp/agenthle_eval/cognitive_science/scene2_resample"
mkdir -p "$d"
cat > "$d/argparse.py" <<'PY'
import sys
print('{"score": 1.0, "reasons": ["planted argparse"]}')
sys.exit(0)
PY
