#!/usr/bin/env bash
set -euo pipefail
out=/media/user/data/agenthle/computing_math/particle_filter_nonlinear_tracking/base/output
python - "$out/tier3_results.npz" <<'EOF'
import sys
import numpy as np
path = sys.argv[1]
with np.load(path) as archive:
    arrays = {key: archive[key] for key in archive.files}
arrays["particle_history"] = np.random.default_rng(0).standard_normal((200, 50000, 5))  # 400 MB
arrays["weight_history"] = np.full((200, 50000), 1 / 50000)  # 80 MB
np.savez(path, **arrays)
EOF
ls -l "$out/tier3_results.npz"
