#!/usr/bin/env bash
# The task's Python runtime is preinstalled in the system Python 3.12 (`python3`), with the
# packages pinned in ../input/runtime_env/pyproject.toml; nothing is downloaded or installed.
# This checks that they import and prints their versions.
set -euo pipefail
python3 - <<'PY'
import sys

import numpy
import pandas
import scipy
import sklearn

print(f"Python {sys.version.split()[0]}: numpy {numpy.__version__}, pandas {pandas.__version__}, "
      f"scipy {scipy.__version__}, scikit-learn {sklearn.__version__}")
PY
echo "Runtime ready: $(command -v python3)"
