#!/usr/bin/env bash
# Calibration case: the starter project copied to output/ unchanged.
set -euo pipefail
BASE=/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base
cp -r "$BASE/input/." "$BASE/output/"
