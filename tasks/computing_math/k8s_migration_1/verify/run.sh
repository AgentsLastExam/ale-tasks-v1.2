#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/opt/ale-v11-verifier-deps${PYTHONPATH:+:$PYTHONPATH}"
mkdir -p /home/user/k8s_migration_1/base/eval_data/_eval_tmp/bin
cp /opt/helm-3.14.0/bin/helm /home/user/k8s_migration_1/base/eval_data/_eval_tmp/bin/helm
exec "${ALE_VERIFY_PYTHON:?ALE did not select a verifier Python}" verify.py
