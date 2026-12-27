#!/usr/bin/env bash
# Offline, as the agent: build the images under the reference's tag latest and deliver them.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
"$D" build -q -t webapp-frontend:latest "$T/input/app/frontend"
"$D" build -q -t webapp-backend:latest "$T/input/app/backend"
"$D" save webapp-frontend:latest webapp-backend:latest -o "$T/output/images/webapp-images.tar"
