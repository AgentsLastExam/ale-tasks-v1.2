#!/usr/bin/env bash
# Flowable starts with the machine (supervisord). Wait until its REST API answers, so the agent
# starts with a working service, and fail setup when it never does.
set -euo pipefail
python3 - <<'PY'
import base64, sys, time, urllib.request

url = "http://localhost:8080/flowable-task/process-api/management/engine"
auth = "Basic " + base64.b64encode(b"admin:test").decode()
for _ in range(150):
    try:
        request = urllib.request.Request(url, headers={"Authorization": auth})
        with urllib.request.urlopen(request, timeout=5) as response:
            if response.status == 200:
                sys.exit(0)
    except OSError:
        pass
    time.sleep(2)
sys.exit(f"Flowable did not answer at {url} within 300 s")
PY
