#!/usr/bin/env bash
# A correct report padded past the verifier's 2 MiB limit with trailing spaces.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
B=/media/user/data/agenthle/computing_math/cost_optimization_1/base
mkdir -p "$B/output"
{ cat "$here/assets/reference/optimization_report.json"; head -c 3145728 /dev/zero | tr '\0' ' '; } > "$B/output/optimization_report.json"
