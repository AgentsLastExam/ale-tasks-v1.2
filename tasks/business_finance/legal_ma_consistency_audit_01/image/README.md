# Reconstruct v1.1 assets

The image contains the original disclosure documents and supplied software.
The verifier separately uses the structured findings. The manifest pins the
SHA-256 of each source file: solver inputs come from the v1.1 task-data
bucket, and the findings come from the older task-data prefix after byte
comparison with the decrypted v1.1 archive. Access to both prefixes requires
an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script checks all downloads before moving the stage asset roots and
refuses to overwrite existing roots. It generates an oracle report directly
from the structured reference findings, which tests scoring but is not an
independent solver-feasible solution. The original prose reference scores
0.2 under its own scorer and is not substituted for this diagnostic oracle.
These local files are still unversioned ALE assets: use ALE's asset checkpoint
and private publication workflow before claiming reportable runs.
