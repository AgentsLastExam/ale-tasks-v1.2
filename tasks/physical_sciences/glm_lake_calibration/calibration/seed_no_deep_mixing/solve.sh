#!/usr/bin/env bash
set -euo pipefail
base=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
python3 - "$base/input/glm3.nml" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
data, count = re.subn(rb"(?im)^([ \t]*deep_mixing[ \t]*=[ \t]*)2\b",
                      rb"\g<1>0", path.read_bytes())
assert count == 1
path.write_bytes(data)
PY
"$base/software/run_glm_from_input.sh" > "$base/output/glm_run.log"
