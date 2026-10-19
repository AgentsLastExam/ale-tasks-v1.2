# Reconstruct v1.1 assets

The image contains the original specification, locked runtime and supplied
scripts. The verifier retains the original reference output, although the
v1.1 scorer evaluates the submission directly. The manifest pins the SHA-256
of source files: solver inputs come from the v1.1 task-data bucket and the
reference comes from the older task-data prefix after byte comparison with the
decrypted v1.1 archive. Access to these prefixes and the historical run
archive requires an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script requires `gcloud` and `uv`, downloads the original source files and
the archived Codex/Astra-high telemetry, and checks their digests. It recovers
the historical agent's final solver from two patches and runs it with pinned
NumPy 1.26.4, then checks the reproduced result digest. The original reference
result scores 0.67, while the recovered solver's result scores 1.0 under the
unchanged evaluator. Results are staged before the script moves the asset
roots; it refuses to overwrite existing roots. Local files remain unversioned
ALE assets: use ALE's asset checkpoint and private publication workflow before
claiming reportable runs.
