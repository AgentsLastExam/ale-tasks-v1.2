#!/usr/bin/env bash
# Offline, as the agent: the input images, a db image with init.sql baked in, delivered gzip-compressed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
"$D" build -q -t webapp-frontend:1.0.0 "$T/input/app/frontend"
"$D" build -q -t webapp-backend:1.0.0 "$T/input/app/backend"
db=$(mktemp -d)
cp "$T/input/app/db/init.sql" "$db/init.sql"
printf 'FROM postgres:15\nCOPY init.sql /docker-entrypoint-initdb.d/init.sql\n' > "$db/Dockerfile"
"$D" build -q -t webapp-db:1.0.0 "$db"
"$D" save webapp-frontend:1.0.0 webapp-backend:1.0.0 webapp-db:1.0.0 | gzip > "$T/output/images/webapp-images.tar"
