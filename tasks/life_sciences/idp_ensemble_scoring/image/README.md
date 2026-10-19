# Reconstructing the v1.1 IDP assets

From a clean task copy, run `materialize_assets.py` with `py7zr==1.0.0`,
`gcloud` authenticated for the v1.1 release bucket, and the release password in
`ALE_REFERENCE_ARCHIVE_PASSWORD`. The script verifies the complete pinned GCS
input inventory and each file's size and release checksum. The reference archive
and micromamba binary are checked by SHA-256. The reference is placed only in
the separate verifier and oracle assets, not the solver image.

The public input cache is resumable and defaults to a directory under
`ALE_CACHE_DIR`, or `~/.cache/ale` when that variable is unset. Set
`ALE_V11_IDP_CACHE_DIR` to choose a different cache. Set
`ALE_V11_IDP_INPUT_DIR` to a local copy of the released input directory to use it
instead of downloading files; its contents are checked against the same release
inventory. `ALE_V11_IDP_MICROMAMBA` can point to a local copy of the pinned
binary. `ALE_V11_IDP_WORKERS` controls concurrency from 1 to 8 (default 2).

The input is about 12 GB. To avoid duplicating it across filesystems, materialize
a task copy on the same filesystem as the cache; input files can then be hard
linked from the cache into the build context. Existing task assets are never
overwritten. The oracle copies the release reference and tests scoring rather
than independently calculating an ensemble solution.
