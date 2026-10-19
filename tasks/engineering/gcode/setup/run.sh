#!/usr/bin/env bash
set -euo pipefail
root=/home/user/gcode/125162_319
install -d -o user -g user "$root" "$root/output"
cp -a assets/input software "$root/"
chown -R user:user "$root"
python3 - "$root" <<'PY'
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
runtime = json.loads(Path('/opt/ale-cam/runtime.json').read_text())
runtime['source_document'] = str(root / 'input/blank.FCStd')
runtime['library_root'] = str(root / 'input/tool-library')
(root / 'software/preview.json').write_text(json.dumps(runtime))
PY
chown user:user "$root/software/preview.json"
runuser -u user -- /opt/ale-cam/python/bin/python "$root/software/check_runtime.py" \
  "$root/software/preview.json" "$root/input/geometry/machining-region.json"
