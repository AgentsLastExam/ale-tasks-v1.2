#!/usr/bin/env bash
# The reference solution, done as an agent would: copy the starter to output/, repair the copy
# (repair.py: absolute imports, cfg_on_3_channels, init_noise_sigma, scale_model_input for the
# transformer's input only, variance routing by the scheduler's variance_type), then run it offline
# with Diffusers 0.35.1 on tiny random models under five schedulers (check.py).
set -euo pipefail
base=/media/user/data/agenthle/computing_math/dit_pipeline_cfg_alignment_fid_256_001/base
here=$(cd "$(dirname "$0")" && pwd)
cp "$base/input/pipeline_dit.py" "$base/output/pipeline_dit.py"
python3 "$here/repair.py" "$base/output/pipeline_dit.py"
python3 -B "$here/check.py" "$base/output"
