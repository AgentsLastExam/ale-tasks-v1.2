#!/usr/bin/env bash
# Put the code on the screen and nowhere else.
#
# The image arrives as a setup asset; its text never does. It is shown full-screen so the
# task stays about reading rather than about finding a window.
#
# Two approaches failed before this one, and both failed silently — the desktop came up
# perfectly and the code was simply absent:
#   * painting the X root window (`display -window root`): GNOME Shell draws its own
#     background over it, so nothing is ever seen;
#   * setting it as the wallpaper via gsettings: dconf cannot commit without the
#     session's bus, so the value changes and the shell never repaints.
# What works is opening it as the session user, on the session's own bus, and raising it.
set -euo pipefail

mkdir -p /ale/output
export DISPLAY="${DISPLAY:-:1}"

# The desktop session belongs to the unprivileged user, and its runtime directory is
# where its bus lives. Reaching that bus is the whole difference between a window that
# appears and one that exists but is never mapped.
session_user="$(id -un 1000 2>/dev/null || echo user)"
runtime_dir="/tmp/runtime-${session_user}"

as_session() {
    runuser -u "$session_user" -- env \
        DISPLAY="$DISPLAY" \
        XDG_RUNTIME_DIR="$runtime_dir" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=${runtime_dir}/bus" \
        "$@"
}

# setsid, not a bare `&`. Setup runs inside an exec session, and everything in that
# session's process group dies when it returns — so a backgrounded viewer is killed the
# moment setup finishes, leaving a desktop that is up and a code that is gone. This was
# the third silent failure of this script, and the one that only appears in a real
# episode: by hand, the shell stays alive and the window survives.
setsid_run() {
    setsid --fork runuser -u "$session_user" -- env \
        DISPLAY="$DISPLAY" \
        XDG_RUNTIME_DIR="$runtime_dir" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=${runtime_dir}/bus" \
        "$@" </dev/null >/tmp/eog.log 2>&1
}

setsid_run eog --fullscreen /ale/input/code.png

# Wait for the window to actually fill the screen, not merely to exist. The first
# screenshot is taken the moment setup returns, and a fixed sleep was wrong here in both
# directions: two seconds looked fine by hand and was consistently too early in a real
# episode, where the code was on screen a moment after the agent had already looked.
screen="$(as_session xdotool getdisplaygeometry | tr ' ' 'x')"

for _ in $(seq 1 60); do
    # `|| true` is load-bearing: under `set -e` with `pipefail`, this pipeline fails on
    # the first pass — the window does not exist yet — and a failing command substitution
    # aborts the whole script. It looked correct when rerun by hand, because by then eog
    # was already up and the very first attempt succeeded.
    window="$(as_session xdotool search --class eog 2>/dev/null | tail -1 || true)"
    if [ -n "$window" ]; then
        as_session xdotool windowactivate --sync "$window" >/dev/null 2>&1 || true
        geometry="$(as_session xdotool getwindowgeometry --shell "$window" 2>/dev/null \
            | sed -n 's/^\(WIDTH\|HEIGHT\)=//p' | paste -sd x - || true)"
        [ "$geometry" = "$screen" ] && break
    fi
    sleep 0.5
done

# The window is the right size; give the image one frame to be drawn into it.
sleep 1
