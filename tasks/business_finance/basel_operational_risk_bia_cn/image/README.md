# Reconstruct v1.1 assets

The image contains the original spreadsheets, schemas, and supplied programs.
The verifier and oracle use separate protected references. The manifest pins
the SHA-256 of each source file: solver inputs come from the v1.1 task-data
bucket, and references come from the older task-data prefix after byte
comparison with the decrypted v1.1 archive. Access to both prefixes requires
an authorized Google Cloud account.

From a clean Task folder with no materialized assets, run:

```bash
python3 image/materialize_assets.py
ale prepare .
ale validate .
```

The script checks every download before moving the stage asset roots, and
refuses to overwrite existing roots. The oracle copies the original gold
classification and calculation, and adds a nonempty log for the scorer; it
tests scoring and is not an independent solver-feasible solution. These local
files are still unversioned ALE assets: use ALE's asset checkpoint and private
publication workflow before claiming reportable runs.
