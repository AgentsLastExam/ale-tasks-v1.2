#!/usr/bin/env bash
# Offline, as the agent: build both images from the input Dockerfiles (warm cache) and deliver them.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
"$D" build -q -t webapp-frontend:1.0.0 "$T/input/app/frontend"
"$D" build -q -t webapp-backend:1.0.0 "$T/input/app/backend"
"$D" save webapp-frontend:1.0.0 webapp-backend:1.0.0 -o "$T/output/images/webapp-images.tar"
