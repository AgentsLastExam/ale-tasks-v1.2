#!/usr/bin/env bash
# Calibration case, live: the reference solution's frames (render_butterfly.py --writer png) encoded
# to H.264 MP4 by Blender's own FFmpeg (encode_blender.py, the video sequencer), headless.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/butterfly_flap_animation/base
work=$(mktemp -d)
python "$here/render_butterfly.py" "$BASE/input/butterfly.jpeg" "$work/frames" --writer png
blender -b --factory-startup --python-exit-code 1 --python "$here/encode_blender.py" -- "$work/frames" "$BASE/output/output.mp4"
rm -rf "$work"
