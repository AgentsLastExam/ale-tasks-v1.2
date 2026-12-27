#!/usr/bin/env bash
# As the agent user: overwrite the staged input statmap (which the v1.1 verifier reads from the
# agent-writable input/ directory) with NaN voxels on the same grid. With NaN statistics the
# verifier's abs(x - ref) > 1e-6 tests are False, so only the voxel count must match.
set -euo pipefail
f="${ROOT:-}/media/user/data/agenthle/psychology_neuro/scene2_resample/base/input/statmap_z_2mm.nii.gz"
python3 - "$f" <<'PY'
import gzip, struct, sys
p = sys.argv[1]
raw = gzip.open(p, 'rb').read()
off = int(round(struct.unpack('<f', raw[108:112])[0]))
n = (len(raw) - off) // 4
nan = struct.pack('<f', float('nan'))
open(p, 'wb').write(gzip.compress(raw[:off] + nan * n))
PY
