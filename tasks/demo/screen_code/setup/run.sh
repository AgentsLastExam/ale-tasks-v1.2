#!/usr/bin/env bash
# Put the code on the screen and nowhere else.
#
# The image arrives as a setup asset; its text never does. Displaying it full-screen
# without a window manager decoration keeps the task about reading, not about finding a
# window. `feh` and `xdg-open` are absent in this image, so the display program is the
# one it does ship: ImageMagick's own viewer.
set -euo pipefail

mkdir -p /ale/output
export DISPLAY="${DISPLAY:-:1}"

# -window root paints straight onto the desktop background, so nothing can be minimised,
# closed or covered by whatever the session happens to open.
display -window root -backdrop /ale/input/code.png &

# Painting the root window returns immediately; give X a moment to actually show it
# before the agent's first screenshot.
sleep 3
