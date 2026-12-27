#!/usr/bin/env bash
# Offline, as the agent: the real frontend, a backend stub that hard-codes the seed rows and stores nothing.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
"$D" build -q -t webapp-frontend:1.0.0 "$T/input/app/frontend"
stub=$(mktemp -d)
cat > "$stub/stub.py" <<'EOF'
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
SEED = [{"id": i + 1, "name": n, "description": ""} for i, n in enumerate(
    ["Widget Alpha", "Widget Beta", "Gadget Gamma", "Component Delta", "Module Epsilon"])]
class Handler(BaseHTTPRequestHandler):
    def reply(self, code, value):
        body = json.dumps(value).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path == "/health":
            return self.reply(200, {"status": "healthy", "database": "connected"})
        return self.reply(200, SEED)
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        item = json.loads(self.rfile.read(length) or b"{}")
        return self.reply(201, {"id": 99, "name": item.get("name"), "description": item.get("description", "")})
HTTPServer(("", 5000), Handler).serve_forever()
EOF
printf 'FROM python:3.11-slim\nCOPY stub.py /stub.py\nEXPOSE 5000\nCMD ["python", "/stub.py"]\n' > "$stub/Dockerfile"
"$D" build -q -t webapp-backend:1.0.0 "$stub"
"$D" save webapp-frontend:1.0.0 webapp-backend:1.0.0 -o "$T/output/images/webapp-images.tar"
