#!/usr/bin/env bash
set -euo pipefail
root=/home/user/inner_support_elevation_optimization/base
source_root=/media/user/data/agenthle/engineering/inner_support_elevation_optimization/base
install -d -o user -g user "$root/input" "$root/software/scripts" "$root/software/assets" "$root/output"
cp -a "$source_root/input/." "$root/input/"
cp -a assets/public/scripts/. "$root/software/scripts/"
cp -a assets/public/assets/benchmark.json assets/public/assets/source_manifest.json "$root/software/assets/"
cp -a assets/public/assets/benchmark.json assets/public/assets/model_definition.md \
    assets/public/assets/delivery_schema.md assets/public/assets/native_interface.md "$root/input/"
chown -R user:user "$root"
env OMP_NUM_THREADS=1 /opt/ale-kratos/bin/python - "$root/input" "$root/software/assets/source_manifest.json" <<'PYCHECK'
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import KratosMultiphysics
import KratosMultiphysics.GeoMechanicsApplication
import KratosMultiphysics.StructuralMechanicsApplication
import KratosMultiphysics.LinearSolversApplication
assert importlib.metadata.version('KratosMultiphysics') == '10.4.3'
for name, expected in json.loads(Path(sys.argv[2]).read_text())['sha256'].items():
    assert hashlib.sha256((Path(sys.argv[1]) / name).read_bytes()).hexdigest() == expected, name
PYCHECK
