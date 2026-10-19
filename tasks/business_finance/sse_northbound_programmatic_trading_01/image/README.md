# Reconstruct v1.1 assets

The image contains the original input and software files. The verifier separately
uses two protected reference files. The manifest pins the SHA-256 of each file:
solver inputs come from the v1.1 task-data bucket, and references come from the
older task-data prefix after byte comparison with the decrypted v1.1 archive.
Access to both prefixes requires an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script checks all downloads before moving them into the stage asset roots,
and refuses to overwrite existing roots. It derives the oracle answers from the
positive fixtures in the original answer key; this tests the scoring path and is
not an independent solver-feasible solution. These local files are still
unversioned ALE assets: use ALE's asset checkpoint and private publication
workflow before claiming reportable runs.
