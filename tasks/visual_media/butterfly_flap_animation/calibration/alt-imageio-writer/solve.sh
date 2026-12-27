#!/usr/bin/env bash
# Calibration case, live: the reference solution's renderer (render_butterfly.py, a copy of
# solution's) encoding with imageio.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/butterfly_flap_animation/base
python "$here/render_butterfly.py" "$BASE/input/butterfly.jpeg" "$BASE/output/output.mp4" --writer imageio
