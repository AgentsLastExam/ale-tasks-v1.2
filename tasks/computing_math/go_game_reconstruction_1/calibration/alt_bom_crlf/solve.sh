#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths),
# then run prepare.sh, further actions an agent could take, when there is one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
# Enter this game first. Restore the fixture's exact filename, metadata
# and encoding below to test them independently from the recorded moves.
python "$here/assets/enter.py" "$(find "$here/assets/files" -name '*.sgf' -print -quit)"
rm -f /media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output/reconstructed_game.sgf
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
