#!/usr/bin/env bash
set -euo pipefail
root=/home/user/k8s_migration_1/base
software=$root/software
output=$root/output
mkdir -p "$output"
cp -a assets/output_test_pos/. "$output/"
# The archived chart tags locally built application images as `latest`, for
# which Kubernetes defaults to Always and attempts to pull from Docker Hub.
# Keep the chart local to this oracle episode and use the images built below.
for deployment in frontend backend; do
    sed -i '/^[[:space:]]*image: /a\          imagePullPolicy: IfNotPresent' \
        "$output/helm/webapp-chart/templates/$deployment-deployment.yaml"
done
# The staged nginx configuration resolves `backend` at startup. The archived
# chart calls its Service `backend-service`; retain that Service for the
# verifier and add the application's expected DNS alias as well.
cat >> "$output/helm/webapp-chart/templates/backend-deployment.yaml" <<'YAML'
---
apiVersion: v1
kind: Service
metadata:
  name: backend
  labels:
    app: webapp
    tier: backend
spec:
  type: ClusterIP
  ports:
    - name: http
      port: 5000
      targetPort: 5000
  selector:
    app: webapp
    tier: backend
YAML
# Make service endpoint names explicit so the live verifier can relate each
# Service port to the corresponding Kubernetes Endpoint port.
for deployment in frontend backend; do
    sed -i '/^[[:space:]]*- port: {{ .Values\./a\      name: http' \
        "$output/helm/webapp-chart/templates/$deployment-deployment.yaml"
done
sed -i '/^[[:space:]]*- port: {{ .Values\./a\      name: postgres' \
    "$output/helm/webapp-chart/templates/db-statefulset.yaml"
"$software/minikube" start --driver=docker --cpus=4 --memory=8192 --kubernetes-version=v1.29.0 --cni=calico --addons=ingress,metrics-server,storage-provisioner
"$software/minikube" image build -t webapp-frontend:latest "$root/input/app/frontend"
"$software/minikube" image build -t webapp-backend:latest "$root/input/app/backend"
"$software/kubectl" create configmap webapp-init-sql --from-file=init.sql="$root/input/app/db/init.sql"
if ! "$software/helm" upgrade --install webapp "$output/helm/webapp-chart" --wait --timeout 10m; then
    "$software/kubectl" get pods,pvc,services -A -o wide || true
    "$software/kubectl" get events -A --sort-by=.lastTimestamp || true
    exit 1
fi
# Helm waits for pod readiness, but endpoint-controller updates are async.
# Wait for all three services to publish ready endpoints before the live checks.
python3 - "$software/kubectl" <<'PY'
import json
import subprocess
import sys
import time

kubectl = sys.argv[1]
deadline = time.monotonic() + 180
services = ("frontend-service", "backend-service", "db-service")
while True:
    ready = True
    for name in services:
        result = subprocess.run(
            [kubectl, "get", "endpoints", name, "-o", "json"],
            text=True, capture_output=True, check=False,
        )
        if result.returncode:
            ready = False
            break
        endpoint = json.loads(result.stdout)
        if not any(item.get("addresses") and item.get("ports") for item in endpoint.get("subsets", [])):
            ready = False
            break
    if ready:
        break
    if time.monotonic() >= deadline:
        raise RuntimeError("Services did not publish ready endpoints within 180 seconds")
    time.sleep(5)
PY
"$software/kubectl" get pods -l app=webapp -o wide
