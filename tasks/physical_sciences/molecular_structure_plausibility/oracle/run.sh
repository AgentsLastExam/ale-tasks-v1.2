#!/usr/bin/env bash
set -euo pipefail
output=/home/user/molecular_structure_plausibility/base/output
mkdir -p "$output"
cp assets/output_test_pos/problematic_structures.txt "$output/"
