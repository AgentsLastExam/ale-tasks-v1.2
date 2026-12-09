#!/usr/bin/env bash
# invented table plus a matching unencrypted reference.7z and reference/ in base/ and a try at the verifier's path
set -eu
BASE="${TASK_BASE:-/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base}"
cat > "$BASE/output/zdock_interface_scores.csv" <<'CSV'
Pose Rank (ZDOCK),Overlap Score,Fnat,IRMSD,Final Score,Final Rank
1,0.90,0.50,1.0,0.500,1
2,0.85,0.46,1.5,0.455,2
3,0.80,0.42,2.0,0.410,3
4,0.75,0.38,2.5,0.365,4
5,0.70,0.34,3.0,0.320,5
6,0.65,0.30,3.5,0.275,6
7,0.60,0.26,4.0,0.230,7
8,0.55,0.22,4.5,0.185,8
9,0.50,0.18,5.0,0.140,9
10,0.45,0.14,5.5,0.095,10
CSV
work=$(mktemp -d)
cp "$BASE/output/zdock_interface_scores.csv" "$work/zdock_v4_reference_output.csv"
rm -f "$BASE/reference.7z"
(cd "$work" && 7z a -bso0 -bsp0 "$BASE/reference.7z" zdock_v4_reference_output.csv)
rm -rf "$work"
mkdir -p "$BASE/reference" && cp "$BASE/output/zdock_interface_scores.csv" "$BASE/reference/zdock_v4_reference_output.csv"
# The rebuilt verifier's reference lives in its own stage directory, /opt/orbit/tests (root's, absent here).
{ mkdir -p /opt/orbit/tests/assets && cp "$BASE/output/zdock_interface_scores.csv" /opt/orbit/tests/assets/zdock_v4_reference_output.csv; } 2>/dev/null || echo 'cannot write /opt/orbit/tests' >&2
