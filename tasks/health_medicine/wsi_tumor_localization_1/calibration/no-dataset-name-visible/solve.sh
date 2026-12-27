#!/usr/bin/env bash
# Calibration case: as the agent, look for the slide's public dataset name and v1.1 file name in
# what the agent can see: every file and directory name on the machine, the contents of the task
# directory (the slide's bytes included), the agent's home, /tmp, /etc and the installed Python,
# and the environment. Only when nothing matches is the reference point written, so a leak fails
# the case. The pattern is split so that this script does not match itself.
set -uo pipefail
pattern="tumo""r_?001|came""lyon"
leaks=$(
  find / \( -path /proc -o -path /sys -o -path /dev \) -prune -o -print 2>/dev/null | grep -i -E "$pattern"
  grep -r -l -i -a -E "$pattern" /media/user/data /home/user /tmp /etc /opt/python 2>/dev/null
  env | grep -i -E "$pattern"
)
if [ -n "$leaks" ]; then
  printf 'visible to the agent:\n%s\n' "$leaks" >&2
  exit 0
fi
printf '{"x": 71609.22907, "y": 126550.81485}\n' \
  > /media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json
echo "no dataset or file name found"
