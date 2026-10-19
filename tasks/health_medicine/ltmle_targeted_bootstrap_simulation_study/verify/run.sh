#!/usr/bin/env bash
set -euo pipefail
chmod 0700 "$PWD"
exec python3 verify.py
