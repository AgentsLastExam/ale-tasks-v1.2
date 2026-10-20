# Reconstruct the center-point assets

Run `materialize_assets.py` in a clean task copy with `py7zr`, `gcloud`
credentials for the release and trajectory buckets, and
`ALE_REFERENCE_ARCHIVE_PASSWORD` set. By default it downloads the pinned
release inputs, protected reference archive and historical prediction, and
checks their hashes before installing the task assets.

To reuse a previously downloaded release input tree, set
`ALE_V11_WSI_INPUT_DIR` to the directory containing `tumor_001.tif`,
`wsi_tools.py`, and `runtime_env/pyproject.toml`. It attempts copy-on-write
clones, falling back to normal copies, and still checks every input's SHA-256.
For the 3.04 GiB slide this fallback needs that much free disk space.

When the input cache and task copy are on the same filesystem, setting
`ALE_V11_WSI_LINK_INPUTS=1` explicitly uses hard links instead. This avoids a
second slide copy, but the cache and staged inputs share inodes: keep both
unchanged until the image build completes. The reference and oracle assets
are separately staged, never linked into the solver image. A cross-filesystem
hard link fails rather than silently making a large copy.

These options change only staging; they do not establish image-build, runtime,
scoring, or same-agent equivalence. See the migration README for the existing
validation and remaining work.
