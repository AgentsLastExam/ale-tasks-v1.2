#!/usr/bin/env bash
# Opens the SMILES editor and checker (Ketcher 3.18.0) served on this machine, in Firefox.
# The server is started at login; this script starts it as well when it is not answering, so the
# editor opens whether or not the desktop session ran the autostart entry.
set -euo pipefail
URL=http://127.0.0.1:8089/index.html

if ! curl -fsS --max-time 3 "$URL" > /dev/null 2>&1; then
  nohup python3 /opt/ketcher/serve_checker.py > "${TMPDIR:-/tmp}/ketcher-server.log" 2>&1 &
  for _ in $(seq 30); do
    curl -fsS --max-time 2 "$URL" > /dev/null 2>&1 && break
    sleep 1
  done
fi
curl -fsS --max-time 3 "$URL" > /dev/null || { echo "the editor's server is not answering on $URL" >&2; exit 1; }

exec firefox --new-window "$URL"
