#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME: python3 is the one /opt/python 3.12
# and reads every input (PyYAML parses the Deployment and HPA, json writes and reads a report);
# jq, grep, sed, awk, diff, file and GNU time work; the four inputs are
# in place, they and input/ share one modification time (so ls -lt singles out no edited file),
# and output/ is empty and writable by the agent. Any failure fails the build.
set -euo pipefail
base=$1
HOME=$(mktemp -d)
export HOME
trap 'rm -rf "$HOME"' EXIT
input=$base/input

test "$(python3 -c 'import sys; print(sys.prefix, sys.version_info[:2])')" = "/opt/python (3, 12)"
test "$(ls "$input")" = "$(printf 'cluster_state.txt\ndeployment.yaml\nfailing_pod.log\ntask_prompt.md')"
test -z "$(ls -A "$base/output")"
test "$(find "$input" -exec stat -c %Y {} + | sort -u | wc -l)" = 1
python3 - "$base" <<'PY'
import json
import sys
from pathlib import Path

import yaml

base = Path(sys.argv[1])
docs = list(yaml.safe_load_all((base / "input/deployment.yaml").read_text()))
assert [d["kind"] for d in docs] == ["Deployment", "HorizontalPodAutoscaler"], docs
limits = docs[0]["spec"]["template"]["spec"]["containers"][0]["resources"]["limits"]
assert limits["memory"] == "256Mi", limits
state = (base / "input/cluster_state.txt").read_text()
assert "deployment.apps/payment-api with revision #16" in state
assert state.count("OOMKilled (exit code 137)") == 6
log = (base / "input/failing_pod.log").read_text()
assert "METRICS_PORT not set" in log
out = base / "output" / "root_cause_analysis.json"
out.write_text(json.dumps({"summary": "smoke"}))
assert json.loads(out.read_text())["summary"] == "smoke"
out.unlink()
print("python", sys.version.split()[0], "PyYAML", yaml.__version__, "read", len(docs), "YAML documents")
PY
jq -n '{a: 1}' > "$HOME/a.json" && test "$(jq -r .a "$HOME/a.json")" = 1
grep -c OOMKilled "$input/cluster_state.txt" > /dev/null
sed -n '45,52p' "$input/deployment.yaml" | grep -q 'initialDelaySeconds: 5'
awk '/http server listening/ {n++} END {if (n != 2) exit 1}' "$input/failing_pod.log"
diff <(echo a) <(echo a)
/usr/bin/time -f %e true 2> /dev/null
file "$input/deployment.yaml" | grep -q text
test -z "$(ls -A "$base/output")"
echo "smoke test passed"
