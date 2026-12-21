#!/usr/bin/env bash
# Reference solution: a coarse but complete SOC GW-BSE run of monolayer MoSe2 with the staged
# structure, pseudopotentials and tools, then the deliverables. Converged numbers need far finer
# grids and many more bands (the literature uses 18x18-24x24 k-points and thousands of bands);
# this is the 6x6 scale most v1.1 runs used, about an hour on 16 CPUs.
#   QE: PBE+SOC, ecutwfc 45 Ry, 6x6x1 SCF; bands.x path G-M-K-G; WFN 6x6 (irreducible, 130 bands),
#       WFNq (q0 = 0.001 b2), WFN_fi 6x6 (full grid) and two shifted WFNq_fi for x/y velocity.
#   BerkeleyGW: epsilon 8 Ry / 120 bands, slab truncation; sigma (GPP) at the irreducible
#       k-points, bands 43-50; kernel and absorption 4v/4c, eqp_co interpolation of Sigma's
#       eqp1.dat, Gaussian 0.03 eV, velocity operator along two in-plane directions, averaged.
# usage: run_gwbse.sh <task base dir> <work dir>
set -euo pipefail
base=$1
work=$2
bin=$base/software/bin
out=$base/output
np=${NP:-16}
mpi() { "$bin/mpirun" -np "$np" "$@"; }

mkdir -p "$work" && cd "$work"
cp "$base/input/Mo.soc.upf" "$base/input/Se.soc.upf" "$work/"

# Structure: MoSe2.vasp, a = 3.3222601414 A, c = 35.4320449829 A. Its second lattice vector is
# hexagonal only to 1e-7, which SOC symmetry detection rejects (angle_rot), so the cell is ibrav 4
# and the in-plane positions are exactly 1/3, 2/3.
read -r -d '' system <<'EOF' || true
  ibrav = 4, A = 3.3222601414, C = 35.4320449829, nat = 3, ntyp = 2,
  ecutwfc = 45.0, noncolin = .true., lspinorb = .true., occupations = 'fixed',
EOF
read -r -d '' atoms <<'EOF' || true
ATOMIC_SPECIES
Mo 95.95 Mo.soc.upf
Se 78.971 Se.soc.upf
ATOMIC_POSITIONS crystal
Mo 0.6666666667 0.3333333333 0.4560057820
Se 0.3333333333 0.6666666667 0.5030602156
Se 0.3333333333 0.6666666667 0.4089538903
EOF

pw_input() {  # calculation nbnd extra-system-lines K_POINTS-block
  # In non-SCF runs conv_thr sets the diagonalization threshold, 0.1 conv_thr / 46 electrons.
  local thr=1.0d-8; [ "$1" = scf ] && thr=1.0d-10
  cat <<EOF
&control
  calculation = '$1', prefix = 'MoSe2', outdir = './tmp', pseudo_dir = '$work'
/
&system
$system
  nbnd = $2,
$3
/
&electrons
  conv_thr = $thr, diago_full_acc = .true.
/
$atoms
$4
EOF
}

kgrid() {  # nk dk1 dk2 dq1 dq2 -> K_POINTS block for QE (BerkeleyGW's kgrid.x, no time reversal)
  local name=kgrid_$1_$2_$3_$4_$5
  cat > "$name.in" <<EOF
$1 $1 1
$2 $3 0.0
$4 $5 0.0
1.0 0.0 0.0
-0.5 0.8660254038 0.0
0.0 0.0 10.6650423
3
1 0.5000000000 0.2886751346 4.863321
2 0.0000000000 0.5773502692 5.365158
2 0.0000000000 0.5773502692 4.361511
$fft
.false.
EOF
  "$bin/kgrid.x" "$name.in" "$name.out" "$name.log" > /dev/null
  cat "$name.out"
}

full_grid() {  # nk dk1 dk2 -> every point of the nk x nk grid (no symmetry reduction)
  "$bin/python" - "$@" <<'PY'
import sys
n, d1, d2 = int(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
print("K_POINTS crystal"); print(n * n)
for i in range(n):
    for j in range(n):
        print(f"{(i + d1) / n:.10f} {(j + d2) / n:.10f} 0.0000000000 1.0")
PY
}

pw2bgw() {  # dir wfn-name nk dk1 dk2 extra
  cat > "$1/pw2bgw.in" <<EOF
&input_pw2bgw
  prefix = 'MoSe2'
  outdir = './tmp'
  real_or_complex = 2
  wfng_flag = .true.
  wfng_file = '$2'
  wfng_kgrid = .true.
  wfng_nk1 = $3
  wfng_nk2 = $3
  wfng_nk3 = 1
  wfng_dk1 = $4
  wfng_dk2 = $5
  wfng_dk3 = 0.0
${6:-}
/
EOF
  (cd "$1" && "$bin/pw2bgw.x" < pw2bgw.in > pw2bgw.out)
  rm -rf "$1"/tmp/MoSe2.save "$1"/tmp/MoSe2.wfc*   # QE's copy; BerkeleyGW reads the converted file
}

stamp() { echo "[$(date +%H:%M:%S)] $*"; }
# Each stage leaves a marker in .done/, so a rerun in the same work dir resumes after it.
todo() { if [ -f ".done/$1" ]; then return 1; fi; stamp "$1"; }
mark() { mkdir -p .done && touch ".done/$1"; }

# The Sandbox's CPUs and MPI as the agent meets them: 16 ranks with no mpirun flags.
stamp "cgroup cpu.max $(cat /sys/fs/cgroup/cpu.max 2>/dev/null || echo n/a); OMP_NUM_THREADS=${OMP_NUM_THREADS:-unset}; mpirun -np $np started $("$bin/mpirun" -np "$np" hostname | wc -l) ranks"

# ---- 1. SCF ------------------------------------------------------------------------------
if todo scf; then
  mkdir -p qe/scf
  pw_input scf 52 "" "K_POINTS automatic
6 6 1 0 0 0" > qe/scf/scf.in
  (cd qe/scf && mpi "$bin/pw.x" -nk 4 -in scf.in > scf.out)
  grep -q 'convergence has been achieved' qe/scf/scf.out
  mark scf
fi
fft=$(sed -n 's/.*FFT dimensions: ( *\([0-9]*\), *\([0-9]*\), *\([0-9]*\)).*/\1 \2 \3/p' qe/scf/scf.out | head -1)

nscf() {  # dir calculation nbnd K_POINTS-block
  mkdir -p "$1" && cp -r qe/scf/tmp "$1/"
  pw_input "$2" "$3" "" "$4" > "$1/pw.in"
  (cd "$1" && mpi "$bin/pw.x" -nk 4 -in pw.in > pw.out)
  grep -q 'JOB DONE' "$1/pw.out"
}

# ---- 2. band structure along G-M-K-G (bands.x gnuplot blocks) -----------------------------
if todo bands; then
  nscf qe/bands bands 60 "K_POINTS crystal_b
4
0.0 0.0 0.0 40
0.5 0.0 0.0 23
0.3333333333 0.3333333333 0.0 46
0.0 0.0 0.0 1"
  cat > qe/bands/bands_pp.in <<'EOF'
&bands
  prefix = 'MoSe2', outdir = './tmp', filband = 'MoSe2_bands.dat', lsym = .false.
/
EOF
  (cd qe/bands && "$bin/bands.x" < bands_pp.in > bands_pp.out)
  test -s qe/bands/MoSe2_bands.dat.gnu
  mark bands
fi

# ---- 3. wavefunctions for BerkeleyGW ------------------------------------------------------
if todo wfn; then
  nscf qe/wfn bands 130 "$(kgrid 6 0.0 0.0 0.0 0.0)"
  pw2bgw qe/wfn WFN 6 0.0 0.0 "  rhog_flag = .true.
  rhog_file = 'RHO'
  vxcg_flag = .true.
  vxcg_file = 'VXC'
  vxc_flag = .false."
  mark wfn
fi
if todo wfnq; then
  nscf qe/wfnq bands 52 "$(kgrid 6 0.0 0.0 0.0 0.001)"
  pw2bgw qe/wfnq WFNq 6 0.0 0.006
  mark wfnq
fi
if todo wfn_fi; then
  nscf qe/wfn_fi bands 52 "$(full_grid 6 0.0 0.0)"
  pw2bgw qe/wfn_fi WFN_fi 6 0.0 0.0
  mark wfn_fi
fi
for pol in x y; do
  if [ $pol = x ]; then d1=0.006; d2=0.0; else d1=0.0; d2=0.006; fi
  if todo wfnq_fi_$pol; then
    nscf qe/wfnq_fi_$pol bands 52 "$(full_grid 6 $d1 $d2)"
    pw2bgw qe/wfnq_fi_$pol WFNq_fi 6 $d1 $d2
    mark wfnq_fi_$pol
  fi
done

# the irreducible 6x6 k-points (crystal), for epsilon's q-points and sigma's k-points
kgrid 6 0.0 0.0 0.0 0.0 | awk 'NR>2 && NF==4 {print $1, $2, $3}' > kpoints_irr.txt

# ---- 4. epsilon ---------------------------------------------------------------------------
if todo epsilon; then
mkdir -p bgw/epsilon && cd bgw/epsilon
ln -sf ../../qe/wfn/tmp/WFN WFN
ln -sf ../../qe/wfnq/tmp/WFNq WFNq
{
  echo "epsilon_cutoff 8.0"
  echo "number_bands 120"
  echo "cell_slab_truncation"
  echo "degeneracy_check_override"
  echo "begin qpoints"
  echo "  0.000000000  0.001000000  0.000000000  1.0  1"
  awk '!($1==0 && $2==0) {printf "  %s %s %s  1.0  0\n", $1, $2, $3}' ../../kpoints_irr.txt
  echo "end"
} > epsilon.inp
mpi "$bin/epsilon.cplx.x" > epsilon.out
test -s eps0mat && test -s epsmat
cd "$work"; mark epsilon
fi

# ---- 5. sigma -----------------------------------------------------------------------------
if todo sigma; then
mkdir -p bgw/sigma && cd bgw/sigma
ln -sf ../../qe/wfn/tmp/WFN WFN_inner
ln -sf ../../qe/wfn/tmp/RHO RHO
ln -sf ../../qe/wfn/tmp/VXC VXC
ln -sf ../epsilon/eps0mat eps0mat
ln -sf ../epsilon/epsmat epsmat
{
  echo "screened_coulomb_cutoff 8.0"
  echo "number_bands 120"
  echo "band_index_min 43"
  echo "band_index_max 50"
  echo "cell_slab_truncation"
  echo "dont_use_vxcdat"
  echo "degeneracy_check_override"
  echo "begin kpoints"
  awk '{printf "  %s %s %s  1.0\n", $1, $2, $3}' ../../kpoints_irr.txt
  echo "end"
} > sigma.inp
mpi "$bin/sigma.cplx.x" > sigma.out
test -s eqp1.dat && test -s sigma_hp.log
cd "$work"; mark sigma
fi

# ---- 6. kernel ----------------------------------------------------------------------------
if todo kernel; then
mkdir -p bgw/kernel && cd bgw/kernel
ln -sf ../../qe/wfn/tmp/WFN WFN_co
ln -sf ../epsilon/eps0mat eps0mat
ln -sf ../epsilon/epsmat epsmat
cat > kernel.inp <<'EOF'
number_val_bands 4
number_cond_bands 4
screened_coulomb_cutoff 8.0
use_symmetries_coarse_grid
cell_slab_truncation
EOF
mpi "$bin/kernel.cplx.x" > kernel.out
test -s bsedmat && test -s bsexmat
cd "$work"; mark kernel
fi

# ---- 7. absorption, velocity operator along two in-plane directions -----------------------
for pol in x y; do
  todo absorption_$pol || continue
  mkdir -p bgw/absorption_$pol && cd bgw/absorption_$pol
  ln -sf ../../qe/wfn/tmp/WFN WFN_co
  ln -sf ../../qe/wfn_fi/tmp/WFN_fi WFN_fi
  ln -sf ../../qe/wfnq_fi_$pol/tmp/WFNq_fi WFNq_fi
  ln -sf ../epsilon/eps0mat eps0mat
  ln -sf ../epsilon/epsmat epsmat
  ln -sf ../kernel/bsedmat bsedmat
  ln -sf ../kernel/bsexmat bsexmat
  ln -sf ../sigma/eqp1.dat eqp_co.dat
  cat > absorption.inp <<'EOF'
diagonalization
number_val_bands_coarse 4
number_cond_bands_coarse 4
number_val_bands_fine 4
number_cond_bands_fine 4
use_symmetries_coarse_grid
no_symmetries_fine_grid
no_symmetries_shifted_grid
use_velocity
eqp_co_corrections
cell_slab_truncation
gaussian_broadening
energy_resolution 0.03
delta_frequency 0.01
EOF
  mpi "$bin/absorption.cplx.x" > absorption.out
  test -s eigenvalues.dat && test -s eigenvalues_noeh.dat && test -s absorption_eh.dat && test -s absorption_noeh.dat
  cd "$work"; mark absorption_$pol
done

# ---- 8. deliverables ------------------------------------------------------------------------
stamp deliverables
mkdir -p "$out/inputs/qe" "$out/inputs/bgw"
cp qe/bands/MoSe2_bands.dat.gnu "$out/MoSe2_bands.dat.gnu"
cp bgw/sigma/eqp1.dat bgw/sigma/sigma_hp.log "$out/"
cp bgw/absorption_x/eigenvalues.dat bgw/absorption_x/eigenvalues_noeh.dat bgw/absorption_x/absorption_noeh.dat "$out/"
cp bgw/absorption_x/absorption_eh.dat "$out/absorption_production.dat"
for d in scf bands wfn wfnq wfn_fi wfnq_fi_x wfnq_fi_y; do
  mkdir -p "$out/inputs/qe/$d"
  cp qe/$d/*.in "$out/inputs/qe/$d/"
done
cp kgrid_*.in "$out/inputs/qe/"
for d in epsilon sigma kernel absorption_x absorption_y; do
  mkdir -p "$out/inputs/bgw/$d"
  cp bgw/$d/*.inp "$out/inputs/bgw/$d/"
done
"$bin/python" - "$work" "$out" <<'PY'
import sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

work, out = Path(sys.argv[1]), Path(sys.argv[2])
x = np.loadtxt(work / "bgw/absorption_x/absorption_eh.dat")
y = np.loadtxt(work / "bgw/absorption_y/absorption_eh.dat")
avg = 0.5 * (x + y)
avg[:, 0] = x[:, 0]
header = "Column 1: omega (eV)\nColumn 2: eps2(omega)\nColumn 3: eps1(omega)\nColumn 4: JDOS(omega)\naverage of the x and y velocity runs"
np.savetxt(out / "absorption_eh.dat", avg, fmt="%16.9f", header=header)

fig, ax = plt.subplots(figsize=(7, 4.5))
ax.plot(avg[:, 0], avg[:, 1], "k-", lw=1.2, label="GW-BSE (e-h)")
noeh = 0.5 * (np.loadtxt(work / "bgw/absorption_x/absorption_noeh.dat") + np.loadtxt(work / "bgw/absorption_y/absorption_noeh.dat"))
ax.plot(noeh[:, 0], noeh[:, 1], "r--", lw=1.0, label="GW-RPA (no e-h)")
ax.set_xlim(1.0, 4.5); ax.set_xlabel("Photon energy (eV)"); ax.set_ylabel(r"$\varepsilon_2$")
ax.set_title("Monolayer MoSe2, SOC GW-BSE, in-plane average"); ax.legend()
fig.tight_layout(); fig.savefig(out / "exciton_absorption_spectra_avg.png", dpi=150); plt.close(fig)

blocks, cur = [], []
for line in (out / "MoSe2_bands.dat.gnu").read_text().splitlines():
    if line.strip():
        cur.append([float(v) for v in line.split()[:2]])
    elif cur:
        blocks.append(np.array(cur)); cur = []
if cur:
    blocks.append(np.array(cur))
vbm = blocks[45][:, 1].max()
fig, ax = plt.subplots(figsize=(6, 5))
for b in blocks:
    ax.plot(b[:, 0], b[:, 1] - vbm, "b-", lw=0.8)
k = blocks[0][:, 0]
ticks = [k[0], k[40], k[63], k[-1]]
ax.set_xticks(ticks); ax.set_xticklabels([r"$\Gamma$", "M", "K", r"$\Gamma$"])
for t in ticks:
    ax.axvline(t, color="gray", lw=0.5)
ax.set_xlim(k[0], k[-1]); ax.set_ylim(-3, 3); ax.set_ylabel("E - VBM (eV)")
ax.set_title("Monolayer MoSe2, PBE+SOC")
fig.tight_layout(); fig.savefig(out / "MoSe2_bands.png", dpi=150); plt.close(fig)
PY
stamp done
