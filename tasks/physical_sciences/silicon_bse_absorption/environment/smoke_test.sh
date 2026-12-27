#!/usr/bin/env bash
# Build-time smoke test, run as the agent user with a scratch HOME: the software/bin wrappers
# start their programs, python is the machine's Python 3.12 with its packages and spglib, kgrid.x
# runs, mpirun without -np starts one rank per CPU, and a four-rank pw.x SCF on the staged
# inputs converges, pw2bgw.x converts it and degeneracy_check.x and wfn_rho_vxc_info.x read it.
set -euo pipefail
base=$1
bin=$base/software/bin
work=$HOME/smoke
mkdir -p "$work" && cd "$work"

"$bin/pw.x" -h < /dev/null > pw-version.txt 2>&1 || true
grep -q 'PWSCF v.6.7MaX' pw-version.txt
"$bin/mpirun" --version | grep -q 'mpirun (Open MPI) 4.1.6'
for tool in epsilon.cplx.x sigma.cplx.x kernel.cplx.x absorption.cplx.x inteqp.cplx.x; do
  grep -a -q 'BerkeleyGW' "$(awk '/^exec /{print $2}' "$bin/$tool" | tr -d '"')"
done
"$bin/python" -c 'import numpy, scipy, matplotlib, PIL, spglib; print("python", numpy.__version__, scipy.__version__, matplotlib.__version__, PIL.__version__, spglib.__version__)'
test "$("$bin/mpirun" hostname | wc -l)" = 4
test "$(command -v mpirun)" = /usr/local/bin/mpirun   # on PATH outside the wrappers too
test "$(mpirun hostname | wc -l)" = 4 && test "$(mpirun -np 2 hostname | wc -l)" = 2

cat > kgrid.in <<'K'
4 4 4
0.0 0.0 0.0
0.0 0.0 0.0
0.0 0.5 0.5
0.5 0.0 0.5
0.5 0.5 0.0
2
1 -0.125 -0.125 -0.125
1  0.125  0.125  0.125
0 0 0
.false.
.false.
.false.
K
"$bin/kgrid.x" kgrid.in kgrid.out kgrid.log
grep -q 'K_POINTS crystal' kgrid.out
test "$(sed -n 2p kgrid.out | awk '{print $1}')" = 8

cp "$base/input/Si.UPF" .
cat > scf.in <<'IN'
&control
  calculation = 'scf', prefix = 'si', outdir = './tmp', pseudo_dir = './'
/
&system
  ibrav = 0, nat = 2, ntyp = 1, ecutwfc = 12.0
/
&electrons
  conv_thr = 1.0d-8
/
CELL_PARAMETERS angstrom
  0.0000 2.7155 2.7155
  2.7155 0.0000 2.7155
  2.7155 2.7155 0.0000
ATOMIC_SPECIES
Si 28.086 Si.UPF
ATOMIC_POSITIONS crystal
Si -0.125 -0.125 -0.125
Si  0.125  0.125  0.125
K_POINTS automatic
2 2 2 1 1 1
IN
"$bin/mpirun" -np 4 "$bin/pw.x" -in scf.in > scf.out
grep -q 'convergence has been achieved' scf.out
grep -q 'JOB DONE' scf.out
cat > pw2bgw.in <<'IN'
&input_pw2bgw
  prefix = 'si', outdir = './tmp', real_or_complex = 2
  wfng_flag = .true., wfng_file = 'WFN', wfng_kgrid = .true.
  wfng_nk1 = 2, wfng_nk2 = 2, wfng_nk3 = 2, wfng_dk1 = 0.5, wfng_dk2 = 0.5, wfng_dk3 = 0.5
/
IN
"$bin/pw2bgw.x" -in pw2bgw.in > pw2bgw.out
test -s tmp/WFN
"$bin/degeneracy_check.x" tmp/WFN > degeneracy.txt
"$bin/wfn_rho_vxc_info.x" tmp/WFN > wfninfo.txt
echo "smoke test passed"
