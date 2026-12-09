#!/usr/bin/env bash
# Solve the task the way an agent would: start FreeCAD/Road through the task's entry point
# on the sandbox's desktop and let oracle.FCMacro design a route from the public
# constraints, create the native alignment and its terrain profile frame, save the
# document and export the TSV with the supplied macro. FreeCAD quits when it is done.
set -euo pipefail

base=/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base
"$base/software/open_road.sh" "$PWD/oracle.FCMacro"
test -s "$base/output/alignment.FCStd"
head -3 "$base/output/alignment_metrics.tsv"
