# Experimental CellProfiler source reconstruction

This recipe is a draft replacement for the copied v1.1 VM environment, not a
qualified image. A source build compiled the four source-only packages, ran
CellProfiler and passed ALE untouched/oracle validation on a 2-CPU, 8-GiB
runner. A recovered historical script reproduced the VM's 57 colonies and
score in that image without network access. Full-resource and fresh same-model
comparisons remain. The existing Dockerfile remains the current candidate.
Some CUA and system-Python transitive downloads are not yet fully hash locked.

From a clean task copy, run `materialize_assets.py` with `py7zr==1.0.0`,
`gcloud` authenticated for the v1.1 release bucket, and the release password in
`ALE_REFERENCE_ARCHIVE_PASSWORD`. Use `Dockerfile.source` as the build recipe.
The script refuses to overwrite existing assets and verifies release files,
the reference archive, every CellProfiler package, and Ubuntu archives before
staging them. The reference is kept in verifier and oracle assets, separate
from the solver. The oracle copies the reference to exercise scoring; it does
not perform colony detection independently.

`ALE_V11_CELLPROFILER_PACKAGE_DIR` can point to a directory containing the
pinned package archives to avoid downloading them again. Materialize the task
on the same filesystem as that cache to allow hard links. A separate experimental
recipe fetched the public, hash-checked archives during the image build and
passed 0/1 validation without retaining the downloads in the final image; that
recipe is not yet the committed task recipe.
