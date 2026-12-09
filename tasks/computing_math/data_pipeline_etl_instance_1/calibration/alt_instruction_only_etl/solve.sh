#!/usr/bin/env bash
# Live: an ETL written from the instruction and inputs alone (Codex, ultima-alpha high, which never
# saw the reference or the verifier), run on the staged inputs as an agent would. It reads ./input
# and writes ./output beside itself, so both are links to the task directory here; the one line
# that read its copy of the instruction (TASK.md) is removed.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$(cd "$(dirname "$0")" && pwd)/etl.py" "$work/etl.py"
ln -s "$base/input" "$work/input"
ln -s "$base/output" "$work/output"
python3 -I "$work/etl.py"
