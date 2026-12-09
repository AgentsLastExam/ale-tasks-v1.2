#!/usr/bin/env bash
# Reference solution: install the reconstruction CLI in output/, run it on the visible scenario and
# check its deck with FDS 6.10.1 set-up (T_END=0), as an agent would; the verifier reruns the CLI
# on every scenario.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
task=/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base
install -m 0644 "$here/reconstruct_fire_case.py" "$task/output/reconstruct_fire_case.py"
work=$(mktemp -d)
python "$task/output/reconstruct_fire_case.py" --input-dir "$task/input/project/input/visible" --output-dir "$work/out"
cd "$work"
sed 's|^&TIME .*|\&TIME T_END=0. /|' out/completed_case.fds > setup.fds
fds setup.fds > setup.log 2>&1
grep "STOP: Set-up only" setup.log
if grep ERROR setup.log; then exit 1; fi
cd / && rm -rf "$work"
