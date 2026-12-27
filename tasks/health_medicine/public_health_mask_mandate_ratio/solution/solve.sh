#!/usr/bin/env bash
# The reference solution computes the analysis; it copies no answer.
set -euo pipefail
exec Rscript "$(dirname "$0")/solve.R"
