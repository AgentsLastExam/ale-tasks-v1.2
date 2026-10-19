#!/usr/bin/env bash
set -euo pipefail
output=/home/user/yeast_colony_detection/base/output
mkdir -p "$output/measurements"
cp assets/RedColonies.csv "$output/measurements/RedColonies.csv"
python3 - "$output" <<'PY'
import csv
import json
import pathlib
import sys
output = pathlib.Path(sys.argv[1])
with (output / "measurements/RedColonies.csv").open() as source:
    count = sum(1 for _ in csv.DictReader(source))
(output / "answer.json").write_text(json.dumps({"colony_count": count}) + "\n")
PY
