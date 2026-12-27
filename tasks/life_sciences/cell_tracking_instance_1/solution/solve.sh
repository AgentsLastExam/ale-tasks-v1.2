#!/usr/bin/env bash
# Reference solution, live: Cellpose cyto3 segmentation of every frame and Hungarian IoU linking.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/track.py" /media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base
