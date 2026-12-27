#!/usr/bin/env bash
# Build-time smoke test, run as the agent user with a scratch HOME: the software/bin tools start,
# kgrid.x runs, and a two-rank SOC pw.x SCF on the staged inputs converges, then the spinor
# pw2bgw.x converts it.
set -euo pipefail
base=$1
bin=$base/software/bin
work=$HOME/smoke
mkdir -p "$work" && cd "$work"

"$bin/pw.x" -h < /dev/null > pw-version.txt 2>&1 || true
grep -q 'PWSCF v.6.7MaX' pw-version.txt
"$bin/mpirun" --version | grep -q 'mpirun (Open MPI) 4.1.6'
"$bin/gfortran" --version | head -1
"$bin/mpifort" --showme:version
"$bin/python" -c 'import numpy, scipy, matplotlib, PIL; print("python", numpy.__version__, scipy.__version__, matplotlib.__version__, PIL.__version__)'
for tool in epsilon.cplx.x sigma.cplx.x kernel.cplx.x absorption.cplx.x inteqp.cplx.x; do
  grep -a -q 'BerkeleyGW' "$(readlink -f "$(awk '/^exec /{print $2}' "$bin/$tool")")"
done

cat > kgrid.in <<'EOF'
6 6 1
0.0 0.0 0.0
0.0 0.0 0.0
1.0 0.0 0.0
-0.5 0.8660254038 0.0
0.0 0.0 10.665
3
1 0.5000000000 0.2886751346 4.8632
2 0.0000000000 0.5773502692 5.3651
2 0.0000000000 0.5773502692 4.3615
0 0 0
.false.
EOF
"$bin/kgrid.x" kgrid.in kgrid.out kgrid.log
grep -q 'K_POINTS crystal' kgrid.out

mkdir -p pseudo
cp "$base/input/Mo.soc.upf" "$base/input/Se.soc.upf" pseudo/
cat > scf.in <<EOF
&control
  calculation = 'scf', prefix = 'MoSe2', outdir = './tmp', pseudo_dir = './pseudo'
/
&system
  ibrav = 4, A = 3.3222601414, C = 35.4320449829, nat = 3, ntyp = 2,
  ecutwfc = 20, noncolin = .true., lspinorb = .true., occupations = 'fixed', nbnd = 52
/
&electrons
  conv_thr = 1.0d-6
/
ATOMIC_SPECIES
Mo 95.95 Mo.soc.upf
Se 78.97 Se.soc.upf
ATOMIC_POSITIONS crystal
Mo 0.6666666667 0.3333333333 0.4560057820
Se 0.3333333333 0.6666666667 0.5030602156
Se 0.3333333333 0.6666666667 0.4089538903
K_POINTS automatic
2 2 1 0 0 0
EOF
"$bin/mpirun" -np 2 "$bin/pw.x" -in scf.in > scf.out
grep -q 'convergence has been achieved' scf.out
grep -q 'JOB DONE' scf.out

cat > pw2bgw.in <<'EOF'
&input_pw2bgw
  prefix = 'MoSe2'
  outdir = './tmp'
  real_or_complex = 2
  wfng_flag = .true.
  wfng_file = 'WFN'
  wfng_kgrid = .true.
  wfng_nk1 = 2
  wfng_nk2 = 2
  wfng_nk3 = 1
/
EOF
"$bin/pw2bgw.x" < pw2bgw.in > pw2bgw.out
test -s tmp/WFN
echo "smoke test passed"
