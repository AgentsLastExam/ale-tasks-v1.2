#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
  inputs=/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/inputs
  production="$inputs/bgw/absorption.inp"
  trials="$inputs/study/optics"
  mkdir -p "$trials"
  sed -i '/^diagonalization$/d' "$production"
  { cat "$production"; printf '\nkernel_scaling 1.5\n'; } > "$trials/absorption_scaled.inp"
  sed -e 's/^gaussian_broadening$/voigt_broadening/' \
      -e 's/^energy_resolution .*/energy_resolution_sigma 0.10\nenergy_resolution_gamma 0.05/' \
      "$production" > "$trials/absorption_voigt.inp"
fi
