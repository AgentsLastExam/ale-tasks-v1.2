#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd /media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output
cp "$here/tier2_solver.py" "$here/tier3_solver.py" .
python3 tier3_solver.py --iterations 2500 --seed 7 --output strategy.json
python3 - "$here/prefix.json" <<'PY'
import json
import sys
from pathlib import Path

result = json.loads(Path(sys.argv[1]).read_text())
strategy = json.loads(Path("strategy.json").read_text())
for field in ("average_strategy", "n_iterations", "seed", "final_exploitability"):
    result["tier3"][field] = strategy[field]
Path("results.json").write_text(json.dumps(result))
Path("strategy.json").unlink()
PY
