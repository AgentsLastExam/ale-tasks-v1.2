#!/usr/bin/env bash
# Build-time check of the AmberTools install through the task's own wrapper; run as the agent.
# usage: smoke_test.sh <task base dir> <scratch dir>
set -euo pipefail
base=$1; cd "$2"
W="$base/software/run_ambertools.sh"
N=GLN_phb2_parl_pgam5_model_0
"$W" cpptraj --version > version.txt
grep -q "V6.18.1" version.txt
for tool in tleap cpptraj MMPBSA.py ante-MMPBSA.py antechamber parmchk2; do
  test -x "/opt/ambertools-23/bin/$tool"
done
printf 'source leaprc.protein.ff14SB\nset default PBRadii mbondi3\ncomplex = loadpdb %s/input/complex_structure.pdb\nsaveamberparm complex %s.prmtop %s.inpcrd\nquit\n' \
  "$base" "$N" "$N" > build.leap
"$W" tleap -f build.leap > leap.log
grep -A2 "%FLAG POINTERS" "$N.prmtop" | tail -1 | awk '{exit !($1 == 15228)}'
grep -q "mbondi3" "$N.prmtop"
"$W" ante-MMPBSA.py -p "$N.prmtop" -r "${N}_A.prmtop" -l "${N}_BC.prmtop" -m :1-299 --radii mbondi3 > ante.log
for backend in 0 1; do
  printf '&general\n startframe=1, endframe=1, keep_files=0, use_sander=%s,\n/\n&gb\n igb=8, saltcon=0.150,\n/\n' "$backend" > one.in
  "$W" MMPBSA.py -O -i one.in -o "one$backend.dat" -cp "$N.prmtop" -rp "${N}_A.prmtop" -lp "${N}_BC.prmtop" \
    -y "$base/input/prod.mdcrd" > "mmpbsa$backend.log"
  expected=$([ "$backend" = 0 ] && echo -59.7460 || echo -59.7245)
  awk -v e="$expected" '$1 == "DELTA" && $2 == "TOTAL" {found = 1; d = $3 - e; if (d < -0.01 || d > 0.01) exit 1} END {exit !found}' "one$backend.dat"
done
echo "AmberTools smoke test passed: $(head -1 version.txt)"
