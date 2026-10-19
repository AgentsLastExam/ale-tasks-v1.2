# Experimental CellProfiler source reconstruction

This recipe is a draft replacement for the copied v1.1 VM environment, not a
qualified image. A complete image build, compilation of four source-only
packages, CellProfiler execution, ALE validation, and same-model comparison
remain outstanding. The existing Dockerfile remains the current candidate
until those checks pass. Some CUA transitive downloads are not yet fully hash
locked.

From a clean task copy, run `materialize_assets.py` with `py7zr==1.0.0`,
`gcloud` authenticated for the v1.1 release bucket, and the release password in
`ALE_REFERENCE_ARCHIVE_PASSWORD`. Use `Dockerfile.source` as the build recipe.
The script refuses to overwrite existing assets and verifies release files,
the reference archive, every CellProfiler package, and Ubuntu archives before
staging them. The reference is kept in verifier and oracle assets, separate
from the solver. The oracle copies the reference to exercise scoring; it does
not perform the analysis independently.

`ALE_V11_CELLPROFILER_PACKAGE_DIR` can point to a directory containing the
pinned package archives to avoid downloading them again. Materialize the task
on the same filesystem as that cache to allow hard links. The release's 57
input and software files have been checked against the GCS object metadata;
the four reference files match the existing verifier assets by SHA-256. A
small reconstruction exercised real nested release inputs, real private
references, cached packages and refusal to overwrite. A complete materialized
source build has not yet been tested.
