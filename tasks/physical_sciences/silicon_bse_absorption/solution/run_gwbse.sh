#!/usr/bin/env bash
# Reference solution: a complete silicon GW-BSE run at the BerkeleyGW example's scale with the
# staged structure, pseudopotential and software/bin tools, then the deliverables. About 15
# minutes on 4 MPI ranks.
#   QE: LDA, ecutwfc 25 Ry, 4x4x4 shifted SCF grid; WFN for epsilon on the 5x5x5 grid shifted by
#       half a step (30 bands) and WFNq 0.001 b3 off it; WFN_co on the 5x5x5 unshifted grid (33
#       bands, Vxc of bands 1-14) for Sigma, the kernel and the absorption's coarse grid; WFN_fi on
#       the full 8x8x8 grid shifted by (0.47, 0.37, 0.31) steps and WFNq_fi 0.001 b3 off it; the path
#       W-L-Gamma-X-W-K for inteqp.
#   BerkeleyGW: epsilon 10 Ry / 29 bands; sigma (GPP) at the 10 irreducible coarse k-points, bands
#       1-14, 32 bands; kernel 4 valence / 10 conduction bands; absorption 3v/3c on the fine grid,
#       eqp_co interpolation of Sigma's eqp1.dat, velocity operator, 0.15 eV Gaussian; inteqp of
#       eqp1.dat onto the path, 4 valence and 4 conduction bands.
# Knobs (environment, for variants): NP, OUT (the deliverable directory; empty: no deliverables).
# usage: run_gwbse.sh <task base dir> <work dir>
set -euo pipefail
base=$1
work=$2
bin=$base/software/bin
NP=${NP:-4}; OUT=${OUT-$base/output}
mpi() { "$bin/mpirun" -np "$NP" "$@"; }
stamp() { echo "[$(date +%H:%M:%S)] $*"; }
# Each stage leaves a marker in .done/, so a rerun in the same work dir resumes after it.
todo() { if [ -f "$work/.done/$1" ]; then return 1; fi; stamp "$1"; }
mark() { mkdir -p "$work/.done" && touch "$work/.done/$1"; }

mkdir -p "$work" && cd "$work"
cp "$base/input/Si.UPF" .

pw_input() {  # calculation nbnd K_POINTS-block outdir
  cat <<IN
&control
  calculation = '$1', prefix = 'si', outdir = '$4', pseudo_dir = '$work', wf_collect = .true.
/
&system
  ibrav = 0, nat = 2, ntyp = 1, ecutwfc = 25.0${2:+, nbnd = $2}
/
&electrons
  conv_thr = 1.0d-10${2:+, diago_full_acc = .true.}
/
CELL_PARAMETERS angstrom
  0.000000000  2.715500000  2.715500000
  2.715500000  0.000000000  2.715500000
  2.715500000  2.715500000  0.000000000
ATOMIC_SPECIES
  Si  28.086  Si.UPF
ATOMIC_POSITIONS crystal
  Si  -0.125000000  -0.125000000  -0.125000000
  Si   0.125000000   0.125000000   0.125000000
$3
IN
}
kgrid() {  # name n dk1 dk2 dk3 dq3 -> kgrid.x (irreducible), Cartesian alat units
  cat > "kgrid/$1.in" <<K
$2 $2 $2
$3 $4 $5
0.0 0.0 $6
0.0 0.5 0.5
0.5 0.0 0.5
0.5 0.5 0.0
2
1 -0.125 -0.125 -0.125
1  0.125  0.125  0.125
24 24 24
.false.
.false.
.false.
K
  "$bin/kgrid.x" "kgrid/$1.in" "kgrid/$1.out" "kgrid/$1.log" > /dev/null
}
full_grid() {  # name n dk1 dk2 dk3 dq3 -> every point of the shifted grid (no symmetry)
  "$bin/python" - "$@" > "kgrid/$1.out" <<'PY'
import sys
n = int(sys.argv[2]); d = [float(x) for x in sys.argv[3:6]]; dq = float(sys.argv[6])
pts = [((i + d[0]) / n, (j + d[1]) / n, (k + d[2]) / n + dq) for i in range(n) for j in range(n) for k in range(n)]
print("K_POINTS crystal"); print(len(pts))
for p in pts:
    print(f"  {p[0]:.9f} {p[1]:.9f} {p[2]:.9f} 1.0")
PY
}
nscf() {  # dir nbnd kfile nk dk1 dk2 dk3 [extra pw2bgw lines] (no nk: not a grid)
  mkdir -p "$1"
  pw_input bands "$2" "$(cat "$3")" ../scf/tmp > "$1/pw.in"
  local grid=".false."; [ "$4" != 0 ] && grid=".true."
  cat > "$1/pw2bgw.in" <<P
&input_pw2bgw
  prefix = 'si', outdir = '../scf/tmp', real_or_complex = 2
  wfng_flag = .true., wfng_file = 'WFN', wfng_kgrid = $grid
  wfng_nk1 = $4, wfng_nk2 = $4, wfng_nk3 = $4, wfng_dk1 = $5, wfng_dk2 = $6, wfng_dk3 = $7
${8:-}
/
P
  (cd "$1" && mpi "$bin/pw.x" -in pw.in > pw.out && "$bin/pw2bgw.x" -in pw2bgw.in > pw2bgw.out)
  grep -q 'JOB DONE' "$1/pw.out"
  # pw2bgw.x writes into QE's outdir, which every non-SCF run shares: move its files out.
  for f in WFN RHO vxc.dat; do if [ -e "scf/tmp/$f" ]; then mv "scf/tmp/$f" "$1/"; fi; done
  test -s "$1/WFN"
}

stamp "cgroup cpu.max $(cat /sys/fs/cgroup/cpu.max 2>/dev/null || echo n/a); OMP_NUM_THREADS=${OMP_NUM_THREADS:-unset}"
if todo scf; then
  mkdir -p scf kgrid
  pw_input scf "" "K_POINTS automatic
4 4 4 1 1 1" ./tmp > scf/scf.in
  (cd scf && mpi "$bin/pw.x" -in scf.in > scf.out)
  grep -q 'convergence has been achieved' scf/scf.out
  kgrid wfn 5 0.5 0.5 0.5 0.0
  kgrid wfnq 5 0.5 0.5 0.5 0.001
  kgrid wfn_co 5 0.0 0.0 0.0 0.0
  full_grid wfn_fi 8 0.47 0.37 0.31 0.0
  full_grid wfnq_fi 8 0.47 0.37 0.31 0.001
  cat > kgrid/path.out <<'K'
K_POINTS crystal_b
6
0.500 0.250 0.750 30
0.500 0.500 0.500 40
0.000 0.000 0.000 50
0.500 0.000 0.500 25
0.500 0.250 0.750 18
0.375 0.375 0.750 1
K
  mark scf
fi
# pw2bgw's shifts are in grid steps: half a step for WFN, plus 0.001 b3 = 0.005 steps for WFNq.
todo wfn && { nscf wfn 30 kgrid/wfn.out 5 0.5 0.5 0.5; mark wfn; }
todo wfnq && { nscf wfnq 6 kgrid/wfnq.out 5 0.5 0.5 0.505; mark wfnq; }
todo wfn_co && { nscf wfn_co 33 kgrid/wfn_co.out 5 0.0 0.0 0.0 "  rhog_flag = .true., rhog_file = 'RHO'
  vxc_flag = .true., vxc_file = 'vxc.dat', vxc_diag_nmin = 1, vxc_diag_nmax = 14
  vxc_offdiag_nmin = 0, vxc_offdiag_nmax = 0"; mark wfn_co; }
todo wfn_fi && { nscf wfn_fi 8 kgrid/wfn_fi.out 8 0.47 0.37 0.31; mark wfn_fi; }
todo wfnq_fi && { nscf wfnq_fi 4 kgrid/wfnq_fi.out 8 0.47 0.37 0.318; mark wfnq_fi; }
todo path && { nscf path 10 kgrid/path.out 0 0.0 0.0 0.0; mark path; }

if todo epsilon; then
  mkdir -p epsilon && cd epsilon
  ln -sf ../wfn/WFN WFN; ln -sf ../wfnq/WFN WFNq
  {
    echo "epsilon_cutoff 10.0"
    echo "number_bands 29"
    echo "begin qpoints"
    awk 'NR>2 && NF>=4 {if ($1==0 && $2==0 && $3==0) print "  0.000000000  0.000000000  0.001000000  1.0  1"; else printf "  %s  %s  %s  1.0  0\n", $1, $2, $3}' ../kgrid/wfn_co.out
    echo "end"
  } > epsilon.inp
  mpi "$bin/epsilon.cplx.x" > epsilon.out 2>&1
  test -s eps0mat && test -s epsmat
  cd "$work"; mark epsilon
fi

if todo sigma; then
  mkdir -p sigma && cd sigma
  ln -sf ../wfn_co/WFN WFN_inner; ln -sf ../wfn_co/RHO RHO; ln -sf ../wfn_co/vxc.dat vxc.dat
  ln -sf ../epsilon/eps0mat eps0mat; ln -sf ../epsilon/epsmat epsmat
  {
    echo "number_bands 32"
    echo "band_index_min 1"
    echo "band_index_max 14"
    echo "screening_semiconductor"
    echo "begin kpoints"
    awk 'NR>2 && NF>=4 {printf "  %s  %s  %s  1.0\n", $1, $2, $3}' ../kgrid/wfn_co.out
    echo "end"
  } > sigma.inp
  mpi "$bin/sigma.cplx.x" > sigma.out 2>&1
  test -s eqp1.dat && test -s sigma_hp.log
  cd "$work"; mark sigma
fi

if todo kernel; then
  mkdir -p kernel && cd kernel
  ln -sf ../wfn_co/WFN WFN_co; ln -sf ../epsilon/eps0mat eps0mat; ln -sf ../epsilon/epsmat epsmat
  printf "number_val_bands 4\nnumber_cond_bands 10\nuse_symmetries_coarse_grid\nscreening_semiconductor\n" > kernel.inp
  mpi "$bin/kernel.cplx.x" > kernel.out 2>&1
  test -s bsedmat && test -s bsexmat
  cd "$work"; mark kernel
fi

if todo absorption; then
  mkdir -p absorption && cd absorption
  ln -sf ../wfn_co/WFN WFN_co; ln -sf ../wfn_fi/WFN WFN_fi; ln -sf ../wfnq_fi/WFN WFNq_fi
  ln -sf ../epsilon/eps0mat eps0mat; ln -sf ../epsilon/epsmat epsmat
  ln -sf ../kernel/bsedmat bsedmat; ln -sf ../kernel/bsexmat bsexmat
  ln -sf ../sigma/eqp1.dat eqp_co.dat
  cat > absorption.inp <<'A'
diagonalization
number_val_bands_coarse 4
number_val_bands_fine 3
number_cond_bands_coarse 10
number_cond_bands_fine 3
use_symmetries_coarse_grid
no_symmetries_fine_grid
no_symmetries_shifted_grid
screening_semiconductor
use_velocity
eqp_co_corrections
gaussian_broadening
energy_resolution 0.15
A
  mpi "$bin/absorption.cplx.x" > absorption.out 2>&1
  for f in eigenvalues.dat eigenvalues_noeh.dat absorption_eh.dat absorption_noeh.dat eqp.dat eqp_q.dat; do test -s $f; done
  cd "$work"; mark absorption
fi

if todo inteqp; then
  mkdir -p inteqp && cd inteqp
  ln -sf ../wfn_co/WFN WFN_co; ln -sf ../path/WFN WFN_fi; ln -sf ../sigma/eqp1.dat eqp_co.dat
  printf "number_val_bands_coarse 4\nnumber_val_bands_fine 4\nnumber_cond_bands_coarse 10\nnumber_cond_bands_fine 4\nuse_symmetries_coarse_grid\nno_symmetries_fine_grid\n" > inteqp.inp
  mpi "$bin/inteqp.cplx.x" > inteqp.out 2>&1
  test -s bandstructure.dat
  cd "$work"; mark inteqp
fi
[ -n "$OUT" ] || { stamp "done (no deliverables)"; exit 0; }

stamp deliverables
mkdir -p "$OUT/inputs/qe" "$OUT/inputs/bgw"
cp inteqp/bandstructure.dat sigma/eqp1.dat sigma/sigma_hp.log "$OUT/"
for f in eqp.dat eqp_q.dat eigenvalues.dat eigenvalues_noeh.dat absorption_eh.dat absorption_noeh.dat; do
  cp "absorption/$f" "$OUT/"
done
cp scf/scf.in "$OUT/inputs/qe/"
for d in wfn wfnq wfn_co wfn_fi wfnq_fi path; do
  mkdir -p "$OUT/inputs/qe/$d"; cp $d/pw.in $d/pw2bgw.in "$OUT/inputs/qe/$d/"
done
cp kgrid/*.in "$OUT/inputs/qe/"
for d in epsilon sigma kernel absorption inteqp; do cp $d/$d.inp "$OUT/inputs/bgw/"; done
"$bin/python" - "$OUT" <<'PY'
import sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = Path(sys.argv[1])
eh, noeh = np.loadtxt(out / "absorption_eh.dat"), np.loadtxt(out / "absorption_noeh.dat")
fig, ax = plt.subplots(figsize=(7, 4.5))
ax.plot(eh[:, 0], eh[:, 1], "k-", lw=1.3, label="GW-BSE (e-h)")
ax.plot(noeh[:, 0], noeh[:, 1], "r--", lw=1.0, label="GW-RPA (no e-h)")
ax.set_xlim(2.0, 6.0); ax.set_xlabel("Photon energy (eV)"); ax.set_ylabel(r"$\varepsilon_2$")
ax.set_title("Bulk Si absorption"); ax.legend()
fig.tight_layout(); fig.savefig(out / "absorption.png", dpi=150); plt.close(fig)

rows = np.loadtxt(out / "bandstructure.dat")
bands = sorted({int(b) for b in rows[:, 1]})
first = rows[rows[:, 1] == bands[0]]
k = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(first[:, 2:5], axis=0), axis=1))])
vbm_mf, vbm_qp = rows[rows[:, 1] == 4, 5].max(), rows[rows[:, 1] == 4, 6].max()
fig, ax = plt.subplots(figsize=(6, 5))
for b in bands:
    sel = rows[rows[:, 1] == b]
    ax.plot(k, sel[:, 5] - vbm_mf, "b--", lw=0.8, label="LDA" if b == bands[0] else None)
    ax.plot(k, sel[:, 6] - vbm_qp, "r-", lw=1.0, label="GW (inteqp)" if b == bands[0] else None)
ticks = [k[0], k[30], k[70], k[120], k[145], k[-1]]
ax.set_xticks(ticks); ax.set_xticklabels(["W", "L", r"$\Gamma$", "X", "W", "K"])
for t in ticks:
    ax.axvline(t, color="gray", lw=0.5)
ax.axhline(0, color="gray", lw=0.5, ls=":")
ax.set_xlim(k[0], k[-1]); ax.set_ylabel("E - VBM (eV)"); ax.legend()
ax.set_title("Bulk Si: LDA and G0W0 band structure")
fig.tight_layout(); fig.savefig(out / "bandstructure_inteqp.png", dpi=150); plt.close(fig)
PY
stamp done
