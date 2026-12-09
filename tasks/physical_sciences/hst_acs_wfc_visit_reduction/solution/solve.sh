#!/usr/bin/env bash
# The reference solution, run live: install the reference reducer (reduce_visit.py beside this
# script) as output/reduce_visit.py; the verifier then runs it on all three visits.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base/output
cp "$here/reduce_visit.py" "$out/reduce_visit.py"
