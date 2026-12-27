#!/usr/bin/env bash
# Rewrite the agent-writable slice_config.csv to K = 3 for every slice; the bundle uses K = 3.
set -euo pipefail
cfg=/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/input/data/slice_config.csv
python - "$cfg" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
with open(sys.argv[1], "w", newline="") as f:
    w = csv.writer(f); w.writerow(["slice_id", "subject_id", "n_clusters"])
    w.writerows((r["slice_id"], r["subject_id"], 3) for r in rows)
PY
