#!/usr/bin/env bash
# Opens Magic Tower (input/mota-24.swf) in Ruffle 0.2.0, the Flash player, in Firefox.
# The page is served on 127.0.0.1:8095 from login; this script starts the server as well when it
# is not answering, so the game opens whether or not the desktop session ran the autostart entry.
set -euo pipefail
URL=http://127.0.0.1:8095/index.html

if ! curl -fsS --max-time 3 "$URL" > /dev/null 2>&1; then
  nohup python3 /opt/mota-player/serve_player.py > "${TMPDIR:-/tmp}/mota-player-server.log" 2>&1 &
  for _ in $(seq 30); do
    curl -fsS --max-time 2 "$URL" > /dev/null 2>&1 && break
    sleep 1
  done
fi
curl -fsS --max-time 3 "$URL" > /dev/null || { echo "the game page's server is not answering on $URL" >&2; exit 1; }

exec firefox --new-window "$URL"
