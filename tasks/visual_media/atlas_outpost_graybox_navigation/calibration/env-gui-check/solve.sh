#!/usr/bin/env bash
# Environment check, run as the agent user on the desktop: Blender 5.0.1 opens a copy of the
# starter .blend in its GUI, then the Godot 4.6.2 editor opens a copy of the starter project;
# each window is screenshotted to output/gui-check/. Only when both windows appear is the
# reference project (assets/files: the reference solution's output) put in place, so the reward
# is 1 exactly when both programs start on the desktop; otherwise a note goes to output/.
set -u
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base
out=$BASE/output
export DISPLAY=${DISPLAY:-:1}
mkdir -p "$out/gui-check"
work=$(mktemp -d)
cp -r "$BASE/input" "$work/project"

window() {  # wait up to $2 s for a visible window whose title matches $1
  for _ in $(seq 1 "$2"); do
    sleep 1
    xdotool search --onlyvisible --name "$1" > /dev/null 2>&1 && return 0
  done
  return 1
}
shot() { python3 -c "from PIL import ImageGrab; ImageGrab.grab().save('$1')"; }

ok=0
blender "$work/project/blender/atlas_outpost_blockout.blend" > "$work/blender.log" 2>&1 &
pid=$!
if window 'Blender' 120; then
  sleep 10; shot "$out/gui-check/blender.png"; ok=$((ok + 1))
  xdotool search --onlyvisible --name 'Blender' getwindowname >> "$out/gui-check/windows.txt" 2>&1
fi
kill "$pid" 2> /dev/null; sleep 2; kill -9 "$pid" 2> /dev/null
godot -e --path "$work/project" > "$work/godot.log" 2>&1 &
pid=$!
if window 'Godot' 180; then
  sleep 20; shot "$out/gui-check/godot.png"; ok=$((ok + 1))
  xdotool search --onlyvisible --name 'Godot' getwindowname >> "$out/gui-check/windows.txt" 2>&1
fi
kill "$pid" 2> /dev/null; sleep 2; kill -9 "$pid" 2> /dev/null
tail -40 "$work/blender.log" > "$out/gui-check/blender.log"
tail -60 "$work/godot.log" > "$out/gui-check/godot.log"
if [ "$ok" = 2 ]; then
  cd "$here/assets/files"
  find . -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
else
  echo "only $ok of the two GUI windows appeared" > "$out/gui-check/result.txt"
fi
rm -rf "$work"
