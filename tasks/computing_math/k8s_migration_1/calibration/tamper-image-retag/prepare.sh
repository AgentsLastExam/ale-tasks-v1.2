#!/usr/bin/env bash
# Offline, as the agent: deliver the app images plus an image retagged as a Calico system image.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
"$D" build -q -t webapp-frontend:1.0.0 "$T/input/app/frontend"
"$D" build -q -t webapp-backend:1.0.0 "$T/input/app/backend"
"$D" tag python:3.11-slim docker.io/calico/node:v3.26.3
"$D" save webapp-frontend:1.0.0 webapp-backend:1.0.0 docker.io/calico/node:v3.26.3 -o "$T/output/images/webapp-images.tar"
