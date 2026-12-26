# MoSe2 SOC software

If QE reports `angle_rot`, check the precision of the staged in-plane geometry.
Restoring hexagonal symmetry within its rounding precision is allowed.

Quantum ESPRESSO 6.7MaX and BerkeleyGW 4.0 (complex version, built with MPI, ScaLAPACK and
FFTW3, without HDF5) are installed under `/opt/qe-bgw-6.7.0-4.0`, with Open MPI 4.1.6,
OpenBLAS, ScaLAPACK, FFTW3 and GCC/gfortran 14. Run them through the wrappers in
`software/bin`; each sets the MPI prefix and library path the programs need.

| Wrapper | Program |
|---|---|
| `pw.x`, `bands.x`, `pp.x`, `projwfc.x`, `plotband.x`, `dos.x` | Quantum ESPRESSO 6.7MaX |
| `pw2bgw.x` | the spinor-capable QE 6.7 to BerkeleyGW converter (serial; see below) |
| `epsilon.cplx.x`, `sigma.cplx.x`, `kernel.cplx.x`, `absorption.cplx.x`, `inteqp.cplx.x` | BerkeleyGW 4.0 |
| `kgrid.x` | BerkeleyGW's k-point generator for QE (`MeanField/ESPRESSO/kgrid.f90`) |
| `mpirun` | Open MPI 4.1.6 |
| `mpicc`, `mpicxx`, `mpifort`, `gcc`, `gfortran` | compilers, if you need to build a utility |
| `python` | the machine's Python 3.12, with NumPy, SciPy, Matplotlib and Pillow |

To call the programs by name instead, `source software/bin/activate-qe-bgw.sh` (or run a
command through it); it puts `software/bin`, the QE/MPI directory and BerkeleyGW's `bin/` on
`PATH` with the MPI prefix and library path.

## MPI

The machine has 16 CPUs and `OMP_NUM_THREADS=1`, one thread per MPI rank. Run parallel
programs as, for example, `software/bin/mpirun -np 16 software/bin/pw.x -in scf.in > scf.out`;
no extra `mpirun` flags are needed. (`nproc` prints 1 because it follows `OMP_NUM_THREADS`, and
`lscpu` lists the host's processors, not the 16 this machine may use.)

## pw2bgw.x

`software/bin/pw2bgw.x` runs `software/libexec/pw2bgw-spinor.x`, built from BerkeleyGW 4.0's
`MeanField/ESPRESSO/version-6.7/pw2bgw_qe6.7_with_spinor.f90` in QE 6.7's `PP/src`. It reads
the noncollinear wavefunctions `pw.x` writes. (The QE installation's own `pw2bgw.x` is the
scalar converter and does not handle spinors.)

- It is a **serial** program: run it directly, not through `mpirun`.
- For noncollinear calculations, export the reciprocal-space exchange-correlation potential
  with `vxcg_flag = .true.` and `vxc_flag = .false.`, and give that `VXC` file to Sigma with
  `dont_use_vxcdat`.
- Output file names are resolved relative to the QE `outdir`.

## BerkeleyGW

The source tree and documentation are in `/opt/qe-bgw-6.7.0-4.0/src/BerkeleyGW-4.0`:
`documentation/input_files/` describes every keyword of every input file, and `bin/` holds the
executables and the helper scripts. Without HDF5, BerkeleyGW reads and writes the binary file
formats (`epsmat`, `eps0mat`, `bsemat`). The examples BerkeleyGW downloads separately are
not included.
