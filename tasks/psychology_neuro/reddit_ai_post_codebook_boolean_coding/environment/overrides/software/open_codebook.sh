#!/usr/bin/env bash
# Open the codebook PDF in Evince, the desktop's document viewer.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export DISPLAY="${DISPLAY:-:1}"
nohup evince "$root/input/ai_addiction_codebook.pdf" > /dev/null 2>&1 &
echo "Opened $root/input/ai_addiction_codebook.pdf in Evince"
