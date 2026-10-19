# Reconstruct v1.1 assets

The image contains the original instructions, knowledge bases, query data and
software. The verifier separately uses the original protected shell suite.
The manifest pins the SHA-256 of each source file: solver inputs come from the
v1.1 task-data bucket, and the suite comes from the older task-data prefix after
byte comparison with the decrypted v1.1 archive. Access to these prefixes and
the historical run archive requires an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script checks all downloads before moving the stage asset roots and
refuses to overwrite existing roots. The oracle is reconstructed from the one
successful patch in the archived v1.1 Codex/Astra-high agent telemetry; both
the telemetry and extracted result are checked by SHA-256. It is a historical
agent output, rather than an evaluator reference. These local files are still
unversioned ALE assets: use ALE's asset checkpoint and private publication
workflow before claiming reportable runs.
