#!/usr/bin/env bash
# Run GLM on input/glm3.nml. GLM reads glm3.nml from its working directory and resolves the
# namelist's relative paths against it, so the run happens in a fresh temporary directory
# where bcs/ is input/bcs/ and input/, output/ and software/ are the task's own directories:
# relative paths mean what they meant in v1.1, where GLM ran in the task directory. The
# model's files go where the namelist's out_dir says (output/ as staged). GLM writes its
# messages to Glm.bin-Log.txt in its working directory, not to the terminal; this script
# prints that log on standard output when GLM ends and removes the directory. Arguments are
# passed to GLM; the exit status is GLM's.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
mkdir -p "$TASK_ROOT/output"
RUN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/glm-run.XXXXXX")"
trap 'rm -rf "$RUN_DIR"' EXIT
ln -s "$TASK_ROOT/input/bcs" "$RUN_DIR/bcs"
for entry in input output software; do ln -s "$TASK_ROOT/$entry" "$RUN_DIR/$entry"; done
cp "$TASK_ROOT/input/glm3.nml" "$RUN_DIR/glm3.nml"
cd "$RUN_DIR"
status=0
"$SCRIPT_DIR/glm" "$@" || status=$?
if [ -f Glm.bin-Log.txt ]; then cat Glm.bin-Log.txt; fi
exit "$status"
