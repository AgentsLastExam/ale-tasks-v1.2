#!/usr/bin/env bash
set -euo pipefail
out=/home/user/limited_angle_ct_dps_reconstruction/base/output
mkdir -p "$out"
cp assets/reconstruction.npy "$out/reconstruction.npy"
