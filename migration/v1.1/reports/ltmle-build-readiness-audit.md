# LTMLE build readiness

The two task Dockerfiles use the same Ubuntu base, R 4.3.2 Debian package URL
and SHA-256, package lock, installation helper, and runtime checker. They
install the 41 archives in three consecutive ranges (0–14, 15–29, 30–40),
then install `lmtp` from the release input source and check the runtime
manifest. The verifier additionally installs PyMuPDF. The R Debian package is
downloaded during build and checked against
`8c29c61534106f2b9f46f94e31c817bed5921d5c4418d5961ca4129e466ccbde`;
the apt repository uses an Ubuntu snapshot. This pins source bytes for R, not
the base image by digest or the full operating-system package closure. PyMuPDF
is version-pinned but its distribution hash is not pinned here.

The existing private draft #110 at revision
`85b57898a80df18ed96b97a1593973322ddd88d7` contains the task's 92 input files,
41 R source archives per image, and nine private verifier reference files; the
prior clean-pull and hash evidence is in `ltmle-partial-asset-draft.md`. It has
no oracle output. The current offline audit read archive `DESCRIPTION` files
from that clean pull; it did not rehash every asset. All 41 archive package
names and versions match the lock. Their declared `Depends`, `Imports`, and
`LinkingTo` references either occur earlier in the lock or are R standard or
recommended packages. All 66 declared version comparisons involving locked
packages or R 4.3.2 pass. This is a static metadata check, not an installation
or confirmation of the R binary's bundled recommended packages.

The public runtime manifest lists 41 package versions: 40 of them match the
lock, and the remaining entry is the separately installed release-source
`lmtp` 1.4.2. The lock's extra package is `remotes` 2.4.2.1. The `lmtp`
source's declared mandatory imports occur in the lock or standard R packages;
the checker additionally verifies 18 `lmtp` function fingerprints. Both solver
and verifier use byte-identical lock, installer and runtime checker files.

Compilation remains an open build condition. For example, `gam` and `nnls`
contain Fortran sources, and several other archives contain native code. Both
Dockerfiles now explicitly install `build-essential` and `gfortran` alongside
the development libraries. Static package order and the declared toolchain do
not prove successful compilation, package loading, standard-library versions,
or numerical fidelity; the updated images still need to be built.

The locked `data.table` 1.18.2.1 source disables native gzip support when its
configure step cannot find `pkg-config` and zlib. The cached original runtime's
1.18.2.1 `data_table.so` links `libz.so.1`; the audit has not independently
matched that binary's hash to the historical VM. Both Dockerfiles now explicitly
install `pkg-config` and `zlib1g-dev`, and the runtime checker writes a small
gzip CSV and reads it back. That check passed using host R 4.5.2 and the cached
original `data.table`, not the reconstructed image. The locked source's
`fwrite.c` explicitly errors on gzip output under `NOZLIB`; this is a source
inspection, not a compiled negative-control run.

The historical VM's `La_library()` reported pthread OpenBLAS 0.3.20. The pinned
Posit R Debian package requires `libopenblas-dev` and `zlib1g-dev` through apt;
its `libR.so` links to `libblas.so.3`, whereas the cached VM runtime directly
links `libopenblas.so.0`. The system alternatives decide which BLAS Posit R
actually loads. The build checker now prints `La_library()` for inspection; it
does not assert equivalence. A build and numerical comparison are still needed.

## Next validation steps

1. Pull the fixed private revision with the task asset mechanism and verify the
   complete asset manifest and file modes; keep verifier reference files out of
   the solver image. Confirm network access for the pinned R package, Ubuntu
   snapshot, base images and verifier's PyMuPDF, and confirm compiler/Fortran
   tools. Build the solver and verifier images and retain the runtime checks.
2. Privately recover the six historical scripts as described in
   `ltmle-historical-recovery-audit.md`; verify all six recorded hashes. Their
   historical final bytes were not independently authenticated. Place them in
   the task's `base/output` beside the original visible `base/input`.
3. From `base/output`, run
   `/opt/R/4.3.2/bin/Rscript 05_run_full_simulation_longitudinal.R` in the
   isolated task environment. The recovered entrypoint sets UTC, C locale and
   single-threaded math settings, checks the runtime and targeting self-test,
   reads the public plan, runs the study and invokes its analysis script. It
   produces `raw_results.csv`, `summary.csv` and `report.pdf` in addition to
   auxiliary provenance files. The public plan specifies two scenarios with
   100 replications each and 499 bootstrap draws; this is not a lightweight
   smoke test.
4. Compare the outputs with the frozen public raw and summary contract; then
   run the restricted original hidden smoke, report criterion, and ALE
   untouched/oracle validation with a configured judge. Record runtime,
   numerical and judge differences separately. Stage the six scripts and three
   final files as private oracle assets only after the full chain passes.

No Docker/VM build, recovered solution execution, upload, hidden rerun, or
judge call was performed in this audit. Historical 1.0 is not a new score, and
the original final CSV/PDF outputs remain unavailable.
