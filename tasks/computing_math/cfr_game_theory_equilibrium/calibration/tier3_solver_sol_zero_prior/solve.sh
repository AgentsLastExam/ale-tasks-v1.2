#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths),
# then run prepare.sh, further actions an agent could take, when there is one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
cd /media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output
python3 - <<'PY'
from pathlib import Path

path = Path('tier3_solver.py')
source = path.read_text()
source = source.replace('json.dump({"average_strategy": leduc_average}, handle)',
                        'json.dump({"average_strategy": leduc_average, "regrets": dict(zip(leduc_keys, es_regret)),\n'
                        '               "strategy_sum": dict(zip(leduc_keys, es_strategy_sum))}, handle)')
path.write_text(source)
PY
