#!/usr/bin/env bash
# The reference solution computes the design from input/protocol.json (gsDesign) and writes
# all eight deliverables; it copies no answer.
set -euo pipefail
exec Rscript "$(dirname "$0")/solve.R"
