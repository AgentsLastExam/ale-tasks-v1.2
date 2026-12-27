#!/usr/bin/env bash
set -euo pipefail
# The agent's tools in the real sandbox: FDS through the PATH wrapper (Intel MPI's default fabric)
# runs the reference deck of the visible scenario for 3 s on a coarse mesh, and Smokeview renders
# it under xvfb; the image is kept in output/env_check/.
task=/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base
work=$(mktemp -d)
python3 "$task/output/reconstruct_fire_case.py" --input-dir "$task/input/project/input/visible" --output-dir "$work/out"
cd "$work"
sed -e 's|^&TIME .*|\&TIME T_END=3. /|' -e 's|IJK=45,30,16|IJK=18,12,8|' -e "s|CHID='lab_storage_visible'|CHID='env_check'|" \
    out/completed_case.fds > env_check.fds
fds env_check.fds > fds.log 2>&1
grep "FDS completed successfully" fds.log
printf '%s\n' RENDERDIR ' .' RENDERONCE ' env_check_view' > env_check.ssf
timeout 120 xvfb-run -a -s "-screen 0 1280x800x24" smokeview -runscript env_check > smokeview.log 2>&1 || true
test -s env_check_view.png
mkdir -p "$task/output/env_check"
cp env_check_view.png fds.log smokeview.log "$task/output/env_check/"
cd / && rm -rf "$work"
