#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
test ! -w "$BASE/software"
test ! -e "$BASE/software/python_pkgs"
cp "$here/assets/files$BASE/input/glm3.nml" "$BASE/input/glm3.nml"
bash "$here/prepare.sh"
