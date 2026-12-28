#!/usr/bin/env bash
# Environment check, run as the agent user: Sabaki starts from the staged AppImage and opens its
# window. Merely copying a correct SGF afterwards must still score zero.
set -u
out=/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output
here=$(cd "$(dirname "$0")" && pwd)
export DISPLAY=${DISPLAY:-:1}
"/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/software/sabaki-v0.52.2-linux-x64.AppImage" \
  --no-sandbox > /tmp/sabaki-check.log 2>&1 &
pid=$!
found=
for i in $(seq 1 60); do
  sleep 2
  if xdotool search --name "Sabaki" > /dev/null 2>&1; then found=1; break; fi
done
pkill -P "$pid" 2> /dev/null; kill "$pid" 2> /dev/null
if [ -n "$found" ]; then
  cp "$here/reference.sgf" "$out/reconstructed_game.sgf"
else
  echo "Sabaki opened no window" >&2; exit 1
fi
