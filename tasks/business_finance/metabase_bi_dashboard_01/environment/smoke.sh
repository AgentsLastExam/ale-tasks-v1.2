#!/usr/bin/env bash
# Build-time smoke test, run as the agent account with a scratch HOME (see the Dockerfile).
# Metabase runs on a scratch copy of the software directory, so the shipped application
# database stays as built.
set -euo pipefail
base=$1
work=$(mktemp -d)
cleanup() {
  [ -f "$work/software/metabase.pid" ] && kill "$(cat "$work/software/metabase.pid")" 2> /dev/null || true
  rm -rf "$work"
}
trap cleanup EXIT
export HOME="$work/home"
mkdir -p "$HOME" "$work/software"
for tool in java python python3 pip jsonschema firefox sqlite3 curl jq; do command -v "$tool"; done
java -version 2>&1 | tee "$work/java.txt"
grep -q 'Temurin-21.0.10+7' "$work/java.txt"

cp -r "$base/software/app_db" "$base/software/start_metabase.sh" "$work/software/"
ln -s "$base/software/metabase.jar" "$work/software/metabase.jar"
"$work/software/start_metabase.sh"
for _ in $(seq 1 150); do
  curl -fs http://localhost:3000/api/health 2> /dev/null | grep -q '"ok"' && break
  sleep 2
done
curl -fsS http://localhost:3000/api/health

# Every call succeeds the first time: login, the personal collection Metabase creates on the
# first /api/user/current (a primary-key violation with v1.1's seed), a collection, an MBQL
# question on the Business Analytics database, its result, a dashboard with a heading card.
python - "$base" "$work" <<'PY'
import json, re, sys, urllib.request
import jsonschema

base, work = sys.argv[1:]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
token = None
def call(method, path, body=None):
    req = urllib.request.Request("http://localhost:3000" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Metabase-Session", token)
    with opener.open(req, timeout=120) as r:  # raises on any HTTP error
        assert r.status in (200, 202), (method, path, r.status)
        return json.loads(r.read() or b"null")
cred = open(f"{base}/input/metabase_credentials.txt").read()
token = call("POST", "/api/session", {"username": re.search(r"Email:\s*(\S+)", cred).group(1),
                                      "password": re.search(r"Password:\s*(\S+)", cred).group(1)})["id"]
user = call("GET", "/api/user/current")
assert user["personal_collection_id"], user
collection = call("POST", "/api/collection", {"name": "smoke", "color": "#509EE3", "parent_id": None})
db = next(d for d in call("GET", "/api/database")["data"] if d["name"] == "Business Analytics")
assert db["id"] == 2 and db["details"]["db"] == f"{base}/software/sample_business.sqlite", db
meta = call("GET", "/api/database/2/metadata")
fields = {(t["name"], f["name"]): f["id"] for t in meta["tables"] for f in t["fields"]}
tables = {t["name"]: t["id"] for t in meta["tables"]}
assert {f["base_type"] for t in meta["tables"] for f in t["fields"] if f["name"].endswith("_date")} == {"type/Text"}
query = {"database": 2, "type": "query", "query": {
    "source-table": tables["orders"], "filter": ["=", ["field", fields[("orders", "status")], None], "completed"],
    "aggregation": [["sum", ["field", fields[("orders", "total_amount")], None]], ["count"]]}}
card = call("POST", "/api/card", {"name": "smoke", "display": "scalar", "dataset_query": query,
                                  "visualization_settings": {}, "collection_id": collection["id"]})
rows = call("POST", f"/api/card/{card['id']}/query")["data"]["rows"]
assert rows == [[562406.2, 3138]], rows
dash = call("POST", "/api/dashboard", {"name": "smoke dashboard", "collection_id": collection["id"]})
call("PUT", f"/api/dashboard/{dash['id']}", {"dashcards": [
    {"id": -1, "card_id": None, "row": 0, "col": 0, "size_x": 24, "size_y": 1, "visualization_settings": {
        "virtual_card": {"name": None, "display": "heading", "visualization_settings": {}, "dataset_query": {},
                         "archived": False}, "text": "smoke heading"}},
    {"id": -2, "card_id": card["id"], "row": 1, "col": 0, "size_x": 6, "size_y": 4}]})
assert len(call("GET", f"/api/dashboard/{dash['id']}")["dashcards"]) == 2
schema = json.load(open(f"{base}/input/output_schema.json"))
jsonschema.validate({k: (0 if v["type"] in ("number", "integer") else [] if v["type"] == "array" else {})
                     for k, v in schema["properties"].items()}, schema)
from importlib.metadata import version
print("Metabase API: login, collection, question", rows, "and dashboard", dash["id"], "| jsonschema", version("jsonschema"))
PY

# Firefox loads Metabase's login page.
firefox --version
mkdir -p "$work/ff"
timeout 180 firefox --headless --no-remote --profile "$work/ff" --window-size 1280,900 \
    --screenshot "$work/login.png" http://localhost:3000/auth/login > "$work/ff.log" 2>&1 \
    || { cat "$work/ff.log"; exit 1; }
python - "$work/login.png" <<'PY'
import sys
from PIL import Image
image = Image.open(sys.argv[1])
assert image.size == (1280, 900), image.size
print("Firefox screenshot", image.size)
PY

# Stopped, the copy's dashboard reads back through Recover, the verifier's route.
kill "$(cat "$work/software/metabase.pid")"
for _ in $(seq 1 60); do kill -0 "$(cat "$work/software/metabase.pid")" 2> /dev/null || break; sleep 1; done
java -cp "$base/software/metabase.jar" org.h2.tools.Recover -dir "$work/software/app_db" -db metabase-app
grep -q "'smoke dashboard'" "$work/software/app_db/metabase-app.h2.sql"
echo "Recover read the dashboard back"
