#!/usr/bin/env bash
set -euo pipefail
exec "${ALE_VERIFY_PYTHON:?ALE did not select a verifier Python}" verify.py
