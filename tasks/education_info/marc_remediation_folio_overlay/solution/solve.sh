#!/usr/bin/env bash
# The reference solution, live: copy the starter project to output/submission, install the
# remediation CLI beside this script (written from the instruction, OUTPUT_CONTRACT.md and the
# cataloging policy; standard library only) and run it on the public case as the instruction says.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
cp -r "$base/input/starter_project" "$base/output/submission"
cp "$here/remediate_catalog.py" "$base/output/submission/scripts/remediate_catalog.py"
cd "$base/output/submission"
"$base/software/python3.12" scripts/remediate_catalog.py --case-dir input/public_case --output-dir outputs/public_case
