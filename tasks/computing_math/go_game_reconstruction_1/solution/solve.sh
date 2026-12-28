#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python enter.py assets/ground-truth.sgf
