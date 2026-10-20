# v1.1 SAP source image

The Dockerfile builds the task's pinned R runtime and fetches its public R and
V8 source archives during the build. Their SHA-256 values are checked before
installation. Build-stage source archives do not enter the final image.

In a clean task checkout, with access to the v1.1 release data and the reference
archive password in `ALE_REFERENCE_ARCHIVE_PASSWORD`, run:

```sh
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py
docker build image
```

The materializer stages only the task inputs, isolated verifier reference and
reference-derived scorer fixture. The fixture checks scoring and is not an
independent statistical analysis. R package versions and V8 are pinned in the
source manifests; Ubuntu system packages come from the specified snapshot.
Full-resource validation and a new same-agent comparison remain required.
