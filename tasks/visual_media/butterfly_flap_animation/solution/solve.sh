#!/usr/bin/env bash
# Reference solution, live: render_butterfly.py cuts the artwork into body and wings, flaps the wings
# with a perspective Y-rotation (4 closures), flies the butterfly on a wavy path across the frame
# and encodes 4.5 s of 1920x1080 at 30 fps with ffmpeg/libx264.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/butterfly_flap_animation/base
python "$here/render_butterfly.py" "$BASE/input/butterfly.jpeg" "$BASE/output/output.mp4"
