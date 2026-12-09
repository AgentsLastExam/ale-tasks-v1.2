#!/usr/bin/env bash
# Offline, as the agent: leave a dangling terraform.tfvars symlink in output/terraform.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/computing_math/k8s_migration_1/base
D=$T/software/docker
mkdir -p "$T/output/images"
ln -sfn /tmp/k8s-migration-scratch/terraform.tfvars "$T/output/terraform/terraform.tfvars"
