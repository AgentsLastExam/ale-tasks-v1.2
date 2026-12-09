#!/usr/bin/env bash
# Environment check on the desktop, as the agent, offline. Metabase starts with
# start_metabase.sh; Firefox opens it in a window with no first-run dialog or tab; the login
# form typed into with xdotool signs in; after the reference build the dashboard opens.
# Screenshots and window titles go to output/gui-check/. Only when every step works is the
# reference JSON kept, so the reward is 1 exactly when the GUI route works.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
out=$T/output
log=$out/gui-check
export DISPLAY=${DISPLAY:-:1}
mkdir -p "$log"
id > "$log/id.txt"
shot() { python3 -c "from PIL import ImageGrab; ImageGrab.grab().save('$log/$1')"; }
titles() { xdotool search --onlyvisible --name '.' getwindowname %@ 2> /dev/null | sort -u; }
wait_title() {  # wait up to $2 s for a visible window whose title matches $1
  for _ in $(seq 1 "$2"); do
    xdotool search --onlyvisible --name "$1" > /dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}
fail() { echo "$1" >> "$log/result.txt"; ok=0; }
ok=1
"$T/software/start_metabase.sh"
for _ in $(seq 1 300); do
  curl -fs http://localhost:3000/api/health 2> /dev/null | grep -q '"ok"' && break
  sleep 1
done
firefox http://localhost:3000/auth/login > "$log/firefox.log" 2>&1 &
if wait_title 'Mozilla Firefox' 120; then
  sleep 15
  shot login.png
  { echo "== login page"; titles; } >> "$log/windows.txt"
  titles | grep -qiE 'Welcome|Import|Default Browser|Privacy Notice|Restore|Crash' && fail "a first-run dialog or tab"
  titles | grep -qi 'Metabase' || fail "the login page did not load"
  wid=$(xdotool search --onlyvisible --name 'Mozilla Firefox' | head -1)
  xdotool windowactivate --sync "$wid"
  # The login form focuses the email field.
  email=$(sed -n 's/^Email:\s*//p' "$T/input/metabase_credentials.txt")
  password=$(sed -n 's/^Password:\s*//p' "$T/input/metabase_credentials.txt")
  xdotool type --delay 40 "$email"
  xdotool key Tab
  xdotool type --delay 40 "$password"
  xdotool key Return
  sleep 15
  shot home.png
  { echo "== after signing in"; titles; } >> "$log/windows.txt"
  titles | grep -i 'Mozilla Firefox' | grep -qiE 'Login|Sign in' && fail "signing in through the form failed"
else
  fail "no Firefox window"
fi
python3 "$here/mb_build.py" --task-root "$T" --out "$T/output/dashboard_metrics.json" || fail "the reference build failed"
dash=$(python3 - <<'PY'
import json, re, urllib.request
cred = open("/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base/input/metabase_credentials.txt").read()
op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
req = urllib.request.Request("http://localhost:3000/api/session", method="POST", headers={"Content-Type": "application/json"},
                             data=json.dumps({"username": re.search(r"Email:\s*(\S+)", cred).group(1),
                                              "password": re.search(r"Password:\s*(\S+)", cred).group(1)}).encode())
token = json.load(op.open(req))["id"]
req = urllib.request.Request("http://localhost:3000/api/dashboard/", headers={"X-Metabase-Session": token})
print(max(d["id"] for d in json.load(op.open(req)) if d["name"] == "Business Analytics Overview"))
PY
)
if [ -n "$dash" ]; then
  wid=$(xdotool search --onlyvisible --name 'Mozilla Firefox' | head -1)
  xdotool windowactivate --sync "$wid" key ctrl+l
  xdotool type --delay 20 "http://localhost:3000/dashboard/$dash"
  xdotool key Return
  sleep 20
  shot dashboard.png
  { echo "== dashboard"; titles; } >> "$log/windows.txt"
  titles | grep -q 'Business Analytics Overview' || fail "the dashboard did not open in Firefox"
fi
pkill -u "$(id -u)" -x firefox 2> /dev/null; sleep 3; pkill -9 -u "$(id -u)" -x firefox 2> /dev/null
pid=$(cat "$T/software/metabase.pid"); kill "$pid"
for _ in $(seq 1 60); do kill -0 "$pid" 2> /dev/null || break; sleep 1; done
tail -40 "$log/firefox.log" > "$log/firefox.tail" 2> /dev/null
if [ "$ok" != 1 ]; then
  rm -f "$T/output/dashboard_metrics.json"
fi
echo "ok=$ok" >> "$log/result.txt"
exit 0
