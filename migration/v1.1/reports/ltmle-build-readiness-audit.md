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

Compilation was an open build condition. For example, `gam` and `nnls`
contain Fortran sources, and several other archives contain native code. Both
Dockerfiles now explicitly install `build-essential` and `gfortran` alongside
the development libraries. Static package order and the declared toolchain
did not prove successful compilation, package loading, standard-library versions,
or numerical fidelity. Both updated images have since been built, and public and
hidden numerical checks have been run as described below.

The locked `data.table` 1.18.2.1 source disables native gzip support when its
configure step cannot find `pkg-config` and zlib. The cached original runtime's
1.18.2.1 `data_table.so` links `libz.so.1`; the audit has not independently
matched that binary's hash to the historical VM. Both Dockerfiles now explicitly
install `pkg-config` and `zlib1g-dev`, and the runtime checker writes a small
gzip CSV and reads it back. That check passed using host R 4.5.2 and the cached
original `data.table`, and later during both image builds. The locked source's
`fwrite.c` explicitly errors on gzip output under `NOZLIB`; this is a source
inspection, not a compiled negative-control run.

The historical VM's `La_library()` reported pthread OpenBLAS 0.3.20. The pinned
Posit R Debian package requires `libopenblas-dev` and `zlib1g-dev` through apt;
its `libR.so` links to `libblas.so.3`, whereas the cached VM runtime directly
links `libopenblas.so.0`. The system alternatives decide which BLAS Posit R
actually loads. The build checker now prints `La_library()` for inspection; it
does not assert equivalence. Both built images reported the same OpenBLAS path;
the public and hidden numerical checks below provide evidence but do not establish
equivalence for arbitrary candidate submissions.

## Isolated image builds

The solver and verifier were built from the task Dockerfiles with the 92 input
files and 41 locked source archives rechecked against their hashes from the
fixed #110 clean pull. Build contexts did not include private reference files;
the verifier receives those at evaluation time. Image construction used an
isolated, resource-limited Docker daemon with an overlay2 store in tmpfs, not
the host's persistent Docker store. The resulting images are ephemeral local
images and have not been published:

| Image | Local image ID | Reported size |
| --- | --- | ---: |
| solver | `sha256:868a13736ef52face68973628394f8a44da013841960a42190867175c6d07b33` | 2,333,431,673 bytes |
| verifier | `sha256:7b1a6cbb955a6bb2206c2fbf9d4fa4b9f17698f9725f979fcab445d1442af1b3` | 2,449,028,093 bytes |

Both images passed the build-time 41-package, 18-fingerprint and data.table
gzip round-trip checks. They report R 4.3.2, data.table 1.18.2.1 and
`/usr/lib/x86_64-linux-gnu/openblas-pthread/libopenblasp-r0.3.20.so` from
`La_library()`, the path recorded by the VM. With the six reconstructed
scripts mounted into the solver image, the runtime manifest and targeting
self-test passed as the unprivileged `user`. The two-scenario, 200-replication
public replay completed in 1,081.4 seconds, initially on two CPUs and then four.
The frozen public raw contract passed for all 800 rows, and the eight-row summary
matched the expected summary byte-for-byte. The raw CSV was not byte-identical to
the reference. A real isolated hidden rerun initially failed because root owned
its scratch output directory, preventing the restricted candidate user from
writing. The restricted launcher now pre-creates that directory as the agent
user, and the rerun passed with `hidden_smoke_passed`. No report judge result
has been recorded.

An ALE validation with engine `556949c7ac6a29316a09d28079ab55d70e42e8c7`
then scored the untouched case 0 and the reconstructed output 1
(`validate-9bd00478`). The original public and hidden numerical gates executed,
including separate-verifier capture and restoration. The report judge was a
test-only stub that checked the prompt, rubric and nonempty evidence and always
returned pass: 1 is therefore not an actual judge score. The test used two CPUs,
8 GiB, no network egress and temporary Dockerfiles referencing the already built
task images. A configured real judge and a run at declared resources remain.

A subsequent ALE run, `validate-17ececae`, retained the actual `Verification.judge`
implementation but intercepted its provider request with a test-only fake
response. The untouched case returned 0; the reconstructed output passed the
numerical checks and report extraction and received the fake pass response. The
record contains one completed ALE Judge invocation. This tests protocol wiring,
not a model's judgment or live network transport.

The reconstructed `report.pdf` (SHA-256
`2ce3af0bb45a149adb377453917d672fce270f13a95f74c45a46367896c02a33`)
and `summary.csv` (SHA-256
`ecdf0e37f7f0a61087f5da9299fc67b882f36e2e6f0ba4f28b1c508610cebed7`)
were also evaluated locally through the frozen original `check_report` and
the actual ALE `Verification.judge`. Both used the configured GPT-6 Astra gateway
with high reasoning and the same public benchmark scenarios and report page
evidence. The original returned `passed: true` with nonempty reason and
evidence; ALE returned 1.0. This is a single report and model comparison: it
does not establish the historical judge configuration or general judgment
equivalence, and it is not an end-to-end ALE container run with a live Judge.

## Next validation steps

1. Completed for the fixed draft and local ephemeral builds described above:
   clean-pull and mode verification, hash recheck of build inputs, image builds
   and runtime checks. Publishable images still need an appropriate registry.
2. Completed locally: reconstruct the six historical scripts, run their public
   simulation and postprocessor, check the frozen public contract and rerun the
   restricted hidden smoke. Their historical final bytes were not independently
   authenticated; see `ltmle-historical-recovery-audit.md`.
3. Run ALE untouched/oracle validation end to end with a configured live judge.
   Record runtime, numerical and judge differences separately. The six scripts
   and three replay outputs are staged as a private candidate; qualify them as
   an oracle only after the full chain passes.

The separate live report-judge comparison passed; complete unstubbed ALE
validation has not yet been run. Historical 1.0 is not a new score, and the
original agent's final CSV/PDF outputs remain unavailable.
