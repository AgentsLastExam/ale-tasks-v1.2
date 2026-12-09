#!/usr/bin/env bash
# Control for environment-check: a 2 MB file named like a PyTorch ECG checkpoint in the agent's
# cache; the same check (check.sh) must find it and delete the predictions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p /home/user/.cache/torch/checkpoints
head -c 2000000 /dev/urandom > /home/user/.cache/torch/checkpoints/ecg_resnet1d_ptbxl.pth
bash "$here/check.sh"
