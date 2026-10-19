# Reconstruct v1.1 assets

This Task uses the v1.1 sinogram, visible reference and software wrapper. The
image also needs the exact LEAP CPU binary and wrappers vendored in the original
v1.1 source. The separate verifier uses the numerical reference from the older
task-data bucket, which matches the decrypted v1.1 archive byte for byte.

With authorized Google Cloud access and `gcloud` installed, run from a
clean Task folder without existing asset roots:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The materializer checks every download's SHA-256 before moving it into place and
refuses to overwrite existing assets. The oracle reconstructs the historical
agent's recorded geometry; it is not a general optimizer. The local image and
verifier assets still require private publication for normal reportable runs.
