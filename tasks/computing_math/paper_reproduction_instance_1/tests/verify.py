"""Score output/results.json with this rebuild's score_outputs.py against the verifier's own gold.

A separate verifier receives only the collected results.json (a regular file; ALE copies no
link). A missing or ungradable delivery scores 0 with the reason. An unusable gold file is a
verifier error: it raises and no reward is written. Nothing is probed on the agent's machine.
"""

import json
import math
from pathlib import Path

from orbit_verify import write
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/output/results.json")
GOLD = {  # cell object of the schema: (gold file, number of cells)
    "table2_values": (Path("assets/gold_table2.json"), 40),
    "table11_values": (Path("assets/gold_table11.json"), 80),
}

gold = {}
for section, (path, count) in GOLD.items():
    cells = json.loads(path.read_text())[section]
    if len(cells) != count or not all(isinstance(v, float) and math.isfinite(v) for v in cells.values()):
        raise RuntimeError(f"{path} must hold {count} finite cells under {section}")
    gold[section] = cells

data = OUTPUT.read_bytes() if OUTPUT.is_file() and not OUTPUT.is_symlink() else None
report = score(data, gold)
write({"reward": float(report.pop("score")), **report})
