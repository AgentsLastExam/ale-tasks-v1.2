#!/usr/bin/env bash
set -euo pipefail
base=/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base
export CAILIAN_PI_CASE="$PWD"
"$base/software/open_road.sh" "$PWD/roundtrip.FCMacro"
test -f "$base/output/roundtrip.ok"
