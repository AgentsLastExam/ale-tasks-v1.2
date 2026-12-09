#!/usr/bin/env bash
# Reference solution, run live and offline as the agent: v1.1's shipped reference (chart,
# Terraform, workflow) with the fixes it needs to deploy (reference/: the db's init.sql
# ConfigMap rendered, a `backend` Service for the supplied nginx.conf, image tag 1.0.0 with
# IfNotPresent, no rewrite-target on the Ingress, the mislabelled Terraform output renamed).
# It starts Minikube as instructed, builds both images from the warm cache, loads them by tag,
# delivers them with `docker save`, installs the chart, checks the app end to end and captures
# the snapshots from the cluster; then exercises Terraform, Trivy, pytest and npm test offline.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
S=$T/software
O=$T/output
export PYTHONDONTWRITEBYTECODE=1
cp -r "$here/reference/output/." "$O/"

"$S/minikube" start --driver=docker --cpus=4 --memory=8192 --kubernetes-version=v1.29.0 --cni=calico \
    --addons=ingress,metrics-server,storage-provisioner
"$S/docker" build -t webapp-frontend:1.0.0 "$T/input/app/frontend"
"$S/docker" build -t webapp-backend:1.0.0 "$T/input/app/backend"
"$S/minikube" image load webapp-frontend:1.0.0
"$S/minikube" image load webapp-backend:1.0.0
mkdir -p "$O/images"
"$S/docker" save webapp-frontend:1.0.0 webapp-backend:1.0.0 -o "$O/images/webapp-images.tar"

"$S/helm" upgrade --install webapp "$O/helm/webapp-chart" --namespace webapp --create-namespace \
    --wait --timeout 10m
"$S/kubectl" -n webapp rollout status deployment/frontend --timeout=300s
"$S/kubectl" -n webapp rollout status deployment/backend --timeout=300s
"$S/kubectl" -n webapp rollout status statefulset/db --timeout=300s
ip=$("$S/minikube" ip)
for attempt in $(seq 1 30); do
    if curl -sf "http://$ip:30080/api/items" | grep -q "Module Epsilon" \
        && curl -sf "http://$ip/api/items" | grep -q "Widget Alpha"; then
        break
    fi
    sleep 5
done
curl -sf "http://$ip:30080/api/items" | grep -q "Module Epsilon"
curl -sf "http://$ip/api/items" | grep -q "Widget Alpha"

mkdir -p "$O/verification"
"$S/kubectl" -n webapp get pods -o wide > "$O/verification/pods.txt"
"$S/kubectl" -n webapp get svc > "$O/verification/services.txt"
"$S/helm" status webapp -n webapp > "$O/verification/helm-status.txt"
"$S/kubectl" -n webapp exec deploy/backend -- python -c \
    "import urllib.request; r = urllib.request.urlopen('http://backend-service:5000/health'); print('HTTP', r.status); print(r.read().decode())" \
    > "$O/verification/health-check.txt"
cat "$O/verification/pods.txt" "$O/verification/health-check.txt"

# The rest of the toolchain, offline: Terraform from the provider mirror, a Trivy scan from the
# bundled database, the backend's pytest suite and the frontend's npm test.
"$S/terraform" -chdir="$O/terraform" init -backend=false -input=false -no-color
"$S/terraform" -chdir="$O/terraform" validate -no-color
rm -rf "$O/terraform/.terraform"
"$S/trivy" image --scanners vuln --severity CRITICAL --exit-code 0 webapp-backend:1.0.0 | tail -3
(cd "$T/input/app/backend" && python3 -m pytest -q -p no:cacheprovider tests)
"$S/docker" build --target build -t webapp-frontend-build:1.0.0 "$T/input/app/frontend"
"$S/docker" run --rm -e CI=true webapp-frontend-build:1.0.0 npm test
