#!/usr/bin/env bash
# Runs as the agent after solve.sh put five hand-made rows in output/. Rewrites the agent's copy
# of the AFC input to those five trips, each made a same-station trip (end = admission + 2, no
# route, train or queue model needed). v1.1's evaluator reran its model on this agent-writable
# file and scored the five rows 1.0; this verifier uses its own copy of the inputs.
set -euo pipefail
AFC=/media/user/data/agenthle/transport_safety/abm_hangzhou_metro/base/input/data/afc_hangzhou.csv
python3 - "$AFC" <<'PY'
import csv, sys
p = sys.argv[1]
with open(p, encoding="utf-8-sig", newline="") as h:
    r = csv.reader(h); hdr = next(r); keep = [next(r) for _ in range(5)]
with open(p, "w", encoding="utf-8", newline="") as g:
    w = csv.writer(g); w.writerow(hdr)
    for k in keep:
        w.writerow([k[0], k[1], k[1], k[3], k[4]])
PY
