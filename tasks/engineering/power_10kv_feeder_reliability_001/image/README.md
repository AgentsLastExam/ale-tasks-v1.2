# Reconstruct v1.1 assets

This Task uses the v1.1 feeder data and bootstrap script, and its separate
verifier uses the encrypted v1.1 numerical reference. The earlier bucket's
reference differs and cannot be substituted. The oracle copies that reference
and tests scoring rather than independent solvability.

With authorized Google Cloud access, `gcloud`, `uv`, and the original archive
password in `ALE_REFERENCE_ARCHIVE_PASSWORD`, run from a clean Task folder:

```bash
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py
ale prepare .
ale validate .
```

All downloads, the encrypted archive, and its extracted members are hash
checked before files are moved into place. The script refuses to overwrite
existing asset roots. These local files are unversioned ALE assets and still
need private publication for normal reportable runs. Validation also needs
ALE's artifact-exclusion support.
