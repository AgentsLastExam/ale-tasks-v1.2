#!/usr/bin/env bash
# Starts Metabase 0.54.3 in the background on http://localhost:3000 with this Task's
# application database (app_db/metabase-app.mv.db) and returns once it is ready, that is once
# http://localhost:3000/api/health answers {"status":"ok"} (usually within a minute). Metabase
# then runs in a session of its own, so it keeps running whatever happens to the shell that
# started it. If Java exits while starting, this says so, shows the end of the log, and fails.
# The log is metabase.log and the process id metabase.pid, both beside this script.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
healthy() { curl -fsS --max-time 5 http://localhost:3000/api/health 2> /dev/null | grep -q '"ok"'; }

# Waits until Metabase (process $1) answers; fails if the process exits first.
wait_ready() {
  local pid=$1
  for _ in $(seq 1 300); do
    if healthy; then
      echo "Metabase is ready on http://localhost:3000 (process $pid); log: $here/metabase.log"
      return 0
    fi
    if ! kill -0 "$pid" 2> /dev/null; then
      echo "Metabase (process $pid) exited while starting; the end of $here/metabase.log:" >&2
      tail -n 20 "$here/metabase.log" >&2 || true
      return 1
    fi
    sleep 2
  done
  echo "Metabase (process $pid) is still starting after 10 minutes; it is ready when" \
       "http://localhost:3000/api/health answers {\"status\":\"ok\"}; log: $here/metabase.log"
}

if healthy; then
  echo "Metabase is already running on http://localhost:3000"
  exit 0
fi
if [ -f "$here/metabase.pid" ] && kill -0 "$(cat "$here/metabase.pid")" 2> /dev/null; then
  echo "Metabase is already starting (process $(cat "$here/metabase.pid")); waiting until it is ready"
  wait_ready "$(cat "$here/metabase.pid")"
  exit
fi
export MB_DB_TYPE=h2 MB_DB_FILE="$here/app_db/metabase-app" MB_PLUGINS_DIR="$here/plugins"
export MB_ANON_TRACKING_ENABLED=false MB_CHECK_FOR_UPDATES=false
mkdir -p "$here/plugins"
# Metabase's scheduler names itself after this machine's host name, and aborts when the name
# does not resolve, as on a machine without a network; Java then resolves from this file.
hosts=()
if ! getent hosts "$(hostname)" > /dev/null 2>&1; then
  printf '127.0.0.1 localhost %s\n::1 localhost\n' "$(hostname)" > "$here/.hosts"
  hosts=(-Djdk.net.hosts.file="$here/.hosts")
fi
cd "$here"
# setsid gives Java a session of its own. Until it does, Java is still in this script's process
# group, which the caller may end as soon as this script returns, so this script returns only
# once Metabase answers.
nohup setsid java "${hosts[@]}" -jar "$here/metabase.jar" >> "$here/metabase.log" 2>&1 < /dev/null &
pid=$!
echo "$pid" > "$here/metabase.pid"
echo "Metabase is starting (process $pid); waiting until it is ready"
wait_ready "$pid"
