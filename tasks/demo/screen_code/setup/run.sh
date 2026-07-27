#!/usr/bin/env bash
# Put the code on the screen and nowhere else.
#
# The image arrives as a setup asset; its text never does. It is shown full-screen so the
# task stays about reading rather than about finding a window.
#
# Setup runs as the framework, and a graphical program has to run as the desktop user —
# it cannot talk to somebody else's session. Dropping to that user is one `runuser`
# because the guest service supplies the session's environment; without that this needed
# three variables whose values a task author has no reason to know.
#
# Two earlier versions failed *silently*, with the desktop up and the code simply absent:
# painting the X root window (GNOME draws its own background over it), and setting the
# wallpaper via gsettings (dconf cannot commit without the session bus, so the value
# changes and nothing repaints).
set -euo pipefail

mkdir -p /ale/output

as_agent() { runuser -u user -- "$@"; }

# setsid, not a bare `&`. Everything in an exec session's process group dies when that
# session returns, so a backgrounded viewer is killed the moment setup finishes — which
# by hand looks fine, because there the shell stays alive.
setsid --fork runuser -u user -- eog --fullscreen /ale/input/code.png \
    </dev/null >/tmp/eog.log 2>&1

# Wait for the window to fill the screen, not merely to exist: the first screenshot is
# taken the moment setup returns, and a fixed sleep was consistently too early in a real
# episode while looking correct by hand.
screen="$(as_agent xdotool getdisplaygeometry | tr ' ' 'x')"

for _ in $(seq 1 60); do
    # `|| true` is load-bearing: under `set -e` with `pipefail` this fails on the first
    # pass — the window does not exist yet — and a failing command substitution aborts
    # the script. Rerunning by hand always passed, because by then the viewer was up.
    window="$(as_agent xdotool search --class eog 2>/dev/null | tail -1 || true)"
    if [ -n "$window" ]; then
        as_agent xdotool windowactivate --sync "$window" >/dev/null 2>&1 || true
        geometry="$(as_agent xdotool getwindowgeometry --shell "$window" 2>/dev/null \
            | sed -n 's/^\(WIDTH\|HEIGHT\)=//p' | paste -sd x - || true)"
        [ "$geometry" = "$screen" ] && break
    fi
    sleep 0.5
done

sleep 1
