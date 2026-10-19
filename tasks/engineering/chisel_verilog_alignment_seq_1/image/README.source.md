# Experimental source reconstruction

This recipe is a draft replacement for the original VM-derived toolchain tar.
It is not yet a qualified task image: a complete image build, the offline sbt
compile, ALE validation, and comparison with the v1.1 VM still need to pass.
The existing Dockerfile remains the current migration candidate until then.

In a clean copy of this task, run `materialize_assets.py` with `py7zr==1.0.0`,
`gcloud` authenticated for the v1.1 release bucket, and the release password
in `ALE_REFERENCE_ARCHIVE_PASSWORD`. Use `Dockerfile.source` as the build
recipe. The script refuses to overwrite existing assets.

The recipe obtains release task inputs, pinned official firtool, OSS CAD
Suite, sbt, and Ubuntu Java archives, plus individual locked Maven artifacts.
It verifies their hashes and restores the sbt and Coursier cache layout; the
build checks the main VM tool binaries and compiles the supplied Chisel source
with networking disabled. The reference is materialized only in verifier and
oracle assets; the oracle is a scoring fixture, not an independent solution.

Downloads use a resumable SHA-256-addressed cache under `ALE_CACHE_DIR`, or
`~/.cache/ale` by default. `ALE_V11_CHISEL_CACHE_DIR` changes its location and
`ALE_V11_CHISEL_WORKERS` sets concurrency from 1 to 8 (default 2). Materialize
the task copy on the same filesystem as the cache to permit hard links instead
of duplicating the archives. A sample reconstruction has exercised real GCS
inputs and reference, Maven download resumption, markers, cache sharing, and
refusal to overwrite; it has not downloaded the full toolchain or built an image.
