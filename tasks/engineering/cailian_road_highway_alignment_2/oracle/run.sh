#!/usr/bin/env bash
set -euo pipefail
root=/home/user/cailian_road_highway_alignment_2/base
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
# Generate a native positive fixture by replaying the archived route geometry
# and native object creation; this fixture is not part of the solver setup.
# The original VM's NumPy and Matplotlib packages target its system Python
# 3.10; ALE's transport also installs Python 3.12 in /usr/local/bin.
/usr/bin/python3.10 oracle_route.py "$root/output/route_geometry.json"
export CAILIAN_SOFTWARE="$root/software"
env CAILIAN_SOFTWARE="$CAILIAN_SOFTWARE" \
  xvfb-run -a "$root/software/runtime/FreeCAD.AppImage" \
  --user-cfg "$scratch/oracle-user.cfg" \
  --system-cfg "$scratch/oracle-system.cfg" \
  "$PWD/oracle_create.FCMacro"
rm "$root/output/route_geometry.json"
