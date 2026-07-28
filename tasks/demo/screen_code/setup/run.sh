#!/usr/bin/env bash
# Put the code on the screen, and nowhere the agent can read it.
#
# The image arrives as a setup asset; its text never does. That was not enough: the PNG
# itself sat in /home/user/input for the whole agent phase, and an agent whose file-reading tool
# handles images answered from the file without ever looking at a screen. It scored 1.0
# and proved nothing. The instruction said "the code is not in any file you can open" and
# that was simply false.
#
# Deleting the file after displaying it does not work either. The obvious viewer watches
# the path it opened, and a few seconds later the window is empty — the desktop looks
# fine at the moment setup returns and is blank by the time the agent takes its first
# screenshot, which is the worst kind of failure.
#
# So the pixels are handed to a viewer that holds them in memory and reads no file, and
# the only copy on disk stays under a root-only directory. Setup runs as the framework, so
# it can put a file where the agent cannot follow.
#
# Setup runs as the framework and a graphical program must run as the desktop user — it
# cannot talk to somebody else's session. Dropping to that user is one `runuser` because
# the guest service supplies the session's environment.
#
# Two earlier versions failed *silently*, with the desktop up and the code simply absent:
# painting the X root window (GNOME draws its own background over it), and setting the
# wallpaper via gsettings (dconf cannot commit without the session bus, so the value
# changes and nothing repaints).
set -euo pipefail

mkdir -p /home/user/output /opt/ale-task
chmod 700 /opt/ale-task
mv /home/user/input/code.png /opt/ale-task/code.png
chmod 600 /opt/ale-task/code.png

# The viewer script is world-readable and the image is not. They cannot share a
# directory: the root-only directory is what hides the image, and a script inside it is
# equally unreachable — which is exactly how the first attempt failed, with the viewer
# refusing to start and the desktop looking merely empty.
cat > /usr/local/bin/ale-show.py <<'VIEWER'
"""Show an image read from standard input, full screen, and keep showing it.

Reads bytes rather than a path on purpose: there is then no file for the viewer to watch
and none for the agent to open. The only copy on disk is root's, and this process is
handed the pixels through a pipe.
"""

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, Gtk  # noqa: E402

loader = GdkPixbuf.PixbufLoader()
loader.write(sys.stdin.buffer.read())
loader.close()

window = Gtk.Window()
window.set_decorated(False)
window.fullscreen()
window.add(Gtk.Image.new_from_pixbuf(loader.get_pixbuf()))
window.connect("destroy", Gtk.main_quit)
window.show_all()
Gtk.main()
VIEWER
chmod 644 /usr/local/bin/ale-show.py

# setsid, not a bare `&`. Everything in an exec session's process group dies when that
# session returns, so a backgrounded viewer is killed the moment setup finishes — which
# by hand looks fine, because there the shell stays alive.
setsid --fork sh -c \
    'cat /opt/ale-task/code.png | runuser -u user -- python3 /usr/local/bin/ale-show.py' \
    </dev/null >/tmp/viewer.log 2>&1

as_agent() { runuser -u user -- "$@"; }

# Wait for the window to fill the screen, not merely to exist: the first screenshot is
# taken the moment setup returns, and a fixed sleep was consistently too early in a real
# episode while looking correct by hand.
screen="$(as_agent xdotool getdisplaygeometry | tr ' ' 'x')"

for _ in $(seq 1 60); do
    # `|| true` is load-bearing: under `set -e` with `pipefail` this fails on the first
    # pass — the window does not exist yet — and a failing command substitution aborts
    # the script. Rerunning by hand always passed, because by then the viewer was up.
    window="$(as_agent xdotool search --name 'ale-show' 2>/dev/null | tail -1 || true)"
    if [ -n "$window" ]; then
        as_agent xdotool windowactivate --sync "$window" >/dev/null 2>&1 || true
        geometry="$(as_agent xdotool getwindowgeometry --shell "$window" 2>/dev/null \
            | sed -n 's/^\(WIDTH\|HEIGHT\)=//p' | paste -sd x - || true)"
        [ "$geometry" = "$screen" ] && break
    fi
    sleep 0.5
done

sleep 1
