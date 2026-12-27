"""Verify amber_three_stage_mmgbsa_workflow_instance_1 in a separate verifier.

The collected artifact is the whole output/ directory (links are never collected). The scorer
reads only the regular files directly in it, as text; it never opens a topology or trajectory.
The reference Differences tables are in assets/reference.json (one per GB backend:
mmpbsa_py_energy, MMPBSA.py's default, and sander). See score_bundle.py and workflow_checks.py.
"""

import json
from pathlib import Path

from orbit_verify import write
from score_bundle import REQUIRED_FILES, evaluate_output_bundle

OUTPUT = Path("/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base/output")

reference = json.loads(Path("assets/reference.json").read_text())
present = sorted(p.name for p in OUTPUT.iterdir() if p.is_file() and not p.is_symlink()) if OUTPUT.is_dir() else []
files = {}
for name in REQUIRED_FILES:
    candidate = OUTPUT / name
    if name in present:
        data = candidate.read_bytes()
        if data:
            text = data.decode("utf-8", errors="replace")
            files[name] = text.removeprefix("﻿") if name.endswith(".dat") else text
report = evaluate_output_bundle(files, present_files=present, reference=reference)
write({"reward": float(report.pop("score")), **report})
