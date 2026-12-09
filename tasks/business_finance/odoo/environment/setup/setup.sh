#!/usr/bin/env bash
# PostgreSQL and Odoo start with the machine (supervisord). Wait until Odoo serves odoo_compact's
# login page and answers XML-RPC, so the agent starts with working services, and fail setup when
# it never does.
set -euo pipefail
python3 - <<'PY'
import sys, time, urllib.request, xmlrpc.client
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
deadline = time.time() + 300
while time.time() < deadline:
    try:
        with opener.open("http://localhost:8069/web/login", timeout=30) as response:
            if response.status == 200:
                common = xmlrpc.client.ServerProxy("http://localhost:8069/xmlrpc/2/common")
                if common.authenticate("odoo_compact", "admin@example.com", "admin", {}) == 2:
                    sys.exit(0)
    except (OSError, xmlrpc.client.Error):
        pass
    time.sleep(2)
sys.exit("Odoo did not serve odoo_compact on http://localhost:8069 within 300 s")
PY
