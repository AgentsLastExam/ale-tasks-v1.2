#!/usr/bin/env bash
# A FIFO where compression_report.json belongs: opening it blindly would block.
set -euo pipefail
out=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output
rm -f "$out/compression_report.json"; mkfifo "$out/compression_report.json"
