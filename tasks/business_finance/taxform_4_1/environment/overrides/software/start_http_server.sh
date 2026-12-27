#!/usr/bin/env bash
# Serves the staged input/ directory on http://localhost:8080 (bound to 127.0.0.1), as v1.1's
# start_http_server.bat did with `python -m http.server 8080`. It runs until it is stopped.
cd "$(dirname "$0")/../input"
exec python3 -m http.server 8080 --bind 127.0.0.1
