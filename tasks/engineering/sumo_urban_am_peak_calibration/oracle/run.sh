#!/usr/bin/env bash
set -euo pipefail
out=/home/user/sumo_urban_am_peak_calibration/base/output
input=/home/user/sumo_urban_am_peak_calibration/base/input
runtime_dir=$(mktemp -d)
trap 'rm -rf "$runtime_dir"' EXIT
export UV_PROJECT_ENVIRONMENT="$runtime_dir/venv"
uv sync --frozen --project "$input/runtime_env" --python /usr/bin/python3.10
mkdir -p "$runtime_dir/bin"
cat > "$runtime_dir/bin/sumo" <<'EOF'
#!/bin/sh
exec "$UV_PROJECT_ENVIRONMENT/bin/python" -c 'import sys; from sumo import sumo; sys.exit(sumo())' "$@"
EOF
chmod 0755 "$runtime_dir/bin/sumo"
export PATH="$runtime_dir/bin:$UV_PROJECT_ENVIRONMENT/bin:$PATH"
export PYTHONPATH="$PWD/assets/generator"
python - "$out" <<'PY'
import sys
from pathlib import Path

from make_baselines import build_gold_submission

build_gold_submission(Path(sys.argv[1]))
PY
