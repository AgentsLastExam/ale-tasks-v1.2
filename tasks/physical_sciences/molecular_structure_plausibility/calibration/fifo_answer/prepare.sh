#!/usr/bin/env bash
set -euo pipefail
O=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/output
rm -f "$O/problematic_structures.txt"
mkfifo "$O/problematic_structures.txt"
